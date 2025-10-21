from flask import Flask, request, jsonify
from flask_cors import CORS
from openai import OpenAI
import os
from datetime import datetime

app = Flask(__name__)
CORS(app)

client = OpenAI(api_key="sk-proj....")
sessions = {}

class ChatSession:
    def __init__(self, session_id):
        self.session_id = session_id
        self.mode = 'bot' 
        self.messages = []
        self.pending_messages = [] 
        self.technician_notified = False  
        
    def add_message(self, content, sender):
        msg = {
            'content': content,
            'sender': sender,
            'timestamp': datetime.now().isoformat()
        }
        self.messages.append(msg)
        if sender == 'technician':
            self.pending_messages.append(msg)
        return msg
    
    def get_pending_messages(self):
        pending = self.pending_messages.copy()
        self.pending_messages.clear()
        return pending


def get_or_create_session(session_id):
    if session_id not in sessions:
        sessions[session_id] = ChatSession(session_id)
    return sessions[session_id]


def get_openai_response(messages_history):
    """Get response from OpenAI API using the latest client"""
    try:
        response = client.chat.completions.create(
            model="gpt-4o-mini",  
            messages=messages_history,
            max_tokens=500,
            temperature=0.7
        )
        return response.choices[0].message.content
    except Exception as e:
        print(f"OpenAI API Error: {e}")
        return "I apologize, but I'm having trouble connecting right now. Please try again."


def check_for_technician_request(message):
    """Check if user wants to connect to a technician"""
    keywords = ['connect me to technician']
    message_lower = message.lower()
    return any(keyword in message_lower for keyword in keywords)


def check_for_bot_request(message):
    """Check if user wants to return to bot"""
    message_lower = message.lower()
    return ('switch me back to bot' in message_lower)


@app.route('/chat', methods=['POST'])
def chat():
    data = request.json
    user_message = data.get('message', '')
    session_id = data.get('session_id', 'default')
    
    session = get_or_create_session(session_id)
    
    session.add_message(user_message, 'user')
    
    if session.mode == 'technician':
        if check_for_bot_request(user_message):
            session.mode = 'bot'
            session.technician_notified = False  
            response = "Switching you back to AI assistant. How can I help you?"
            session.add_message(response, 'bot')
            return jsonify({
                'response': response,
                'mode': 'bot',
                'sender': 'bot'
            })
        else:
            if not session.technician_notified:
                response = "I'm connecting you to a technician. Please wait a moment..."
                session.technician_notified = True
                return jsonify({
                    'response': response,
                    'mode': 'technician',
                    'sender': 'bot'
                })
            else:
                return jsonify({
                    'response': None, 
                    'mode': 'technician',
                    'sender': None
                })
    
    if check_for_technician_request(user_message):
        session.mode = 'technician'
        session.technician_notified = True
        response = "I'm connecting you to a technician. Please wait a moment..."
        session.add_message(response, 'bot')
        return jsonify({
            'response': response,
            'mode': 'technician',
            'sender': 'bot'
        })
    
    conversation_history = [
        {"role": "system", "content": "You are a helpful customer support assistant. Be friendly and helpful. If users need human help, suggest they click the 'Human Technician' button."}
    ]
    
    recent_messages = session.messages[-10:]
    for msg in recent_messages:
        if msg['sender'] == 'user':
            conversation_history.append({"role": "user", "content": msg['content']})
        elif msg['sender'] == 'bot':
            conversation_history.append({"role": "assistant", "content": msg['content']})
    
    bot_response = get_openai_response(conversation_history)
    session.add_message(bot_response, 'bot')
    
    return jsonify({
        'response': bot_response,
        'mode': 'bot',
        'sender': 'bot'
    })

@app.route('/poll_messages', methods=['GET'])
def poll_messages():
    """Poll for new messages from technician"""
    session_id = request.args.get('session_id', 'default')
    session = get_or_create_session(session_id)
    
    pending = session.get_pending_messages()
    return jsonify({
        'messages': pending
    })


@app.route('/technician/sessions', methods=['GET'])
def get_sessions():
    """Get all active sessions for technician dashboard"""
    session_data = {}
    for sid, session in sessions.items():
        session_data[sid] = {
            'mode': session.mode,
            'message_count': len(session.messages)
        }
    return jsonify({
        'sessions': session_data
    })


@app.route('/technician/messages/<session_id>', methods=['GET'])
def get_session_messages(session_id):
    """Get all messages for a specific session"""
    if session_id in sessions:
        return jsonify({
            'messages': sessions[session_id].messages
        })
    return jsonify({
        'messages': []
    })


@app.route('/technician/send', methods=['POST'])
def technician_send():
    """Send message from technician to user"""
    data = request.json
    session_id = data.get('session_id')
    message = data.get('message')
    
    if session_id and message:
        session = get_or_create_session(session_id)
        session.add_message(message, 'technician')
        return jsonify({
            'success': True
        })
    
    return jsonify({
        'success': False,
        'error': 'Missing session_id or message'
    }), 400


if __name__ == '__main__':
    print("  User Chat: http://localhost:5000 (open user_chat.html)")
    print("  Technician: http://localhost:5000 (open technician_chat.html)")
    app.run(debug=True, host='0.0.0.0', port=5000)