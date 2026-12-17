from datetime import datetime
import re
import pytz
from flask import Blueprint, jsonify, request
from pymongo.errors import DuplicateKeyError
from app import get_db
from app.utils.auth import token_required, sa_required, hash_password
from app.utils.id_generator import generate_activity_log_id

user_bp = Blueprint('users', __name__)
IST = pytz.timezone('Asia/Kolkata')


def _format_user(user):
    return {
        'id': user['_id'],
        'username': user.get('username'),
        'displayName': user.get('displayName', user.get('username')),
        'email': user.get('email'),
        'avatar': user.get('avatar', ''),
        'userType': user.get('userType', 'a'),
        'upiId': user.get('upiId'),
        'phone': user.get('phone'),
        'createdAt': user.get('createdAt')
    }


def _next_user_id(db):
    users = list(db.users.find({}, {'_id': 1}))
    max_num = 0
    for u in users:
        match = re.match(r'^USR(\d+)$', str(u['_id']))
        if match:
            max_num = max(max_num, int(match.group(1)))
    next_num = max_num + 1
    candidate = f"USR{next_num:03d}"
    while db.users.find_one({'_id': candidate}):
        next_num += 1
        candidate = f"USR{next_num:03d}"
    return candidate


@user_bp.route('', methods=['GET'])
@token_required
def get_users(current_user_id):
    db = get_db()
    users = list(db.users.find({}, {'password': 0}))
    return jsonify([_format_user(u) for u in users]), 200


@user_bp.route('', methods=['POST'])
@sa_required
def create_user(current_user_id, current_user):
    db = get_db()
    data = request.get_json() or {}

    username = (data.get('username') or '').strip()
    password = data.get('password') or ''
    display_name = (data.get('displayName') or '').strip()
    email = (data.get('email') or '').strip().lower()
    user_type = data.get('userType', 'a')
    phone = (data.get('phone') or '').strip()
    upi_id = (data.get('upiId') or '').strip()

    if not username or not password or not display_name or not email:
        return jsonify({'message': 'Username, password, displayName, and email are required'}), 400

    if len(password) < 4:
        return jsonify({'message': 'Password must be at least 4 characters'}), 400

    if user_type not in ('a', 'sa'):
        return jsonify({'message': 'userType must be "a" or "sa"'}), 400

    if db.users.find_one({'username': {'$regex': f'^{re.escape(username)}$', '$options': 'i'}}):
        return jsonify({'message': f'Username "{username}" already exists'}), 409

    if db.users.find_one({'email': {'$regex': f'^{re.escape(email)}$', '$options': 'i'}}):
        return jsonify({'message': f'Email "{email}" already exists'}), 409

    new_user = {
        '_id': _next_user_id(db),
        'username': username,
        'displayName': display_name,
        'email': email,
        'userType': user_type,
        'avatar': '',
        'password': hash_password(password),
        'createdAt': datetime.now(IST).isoformat()
    }
    if phone:
        new_user['phone'] = phone
    if upi_id:
        new_user['upiId'] = upi_id

    try:
        db.users.insert_one(new_user)
    except DuplicateKeyError:
        return jsonify({'message': 'Username or email already exists'}), 409

    db.activity_logs.insert_one({
        '_id': generate_activity_log_id(),
        'userId': current_user_id,
        'action': 'create_user',
        'details': f"Created user {username} ({new_user['_id']}, role={user_type})",
        'timestamp': datetime.now(IST)
    })

    return jsonify(_format_user(new_user)), 201


@user_bp.route('/<user_id>', methods=['PUT'])
@sa_required
def update_user(current_user_id, current_user, user_id):
    db = get_db()
    target = db.users.find_one({'_id': user_id})
    if not target:
        return jsonify({'message': 'User not found'}), 404

    data = request.get_json() or {}
    updates = {}

    if 'displayName' in data and (data['displayName'] or '').strip():
        updates['displayName'] = data['displayName'].strip()
    if 'email' in data and (data['email'] or '').strip():
        new_email = data['email'].strip().lower()
        existing = db.users.find_one({
            '_id': {'$ne': user_id},
            'email': {'$regex': f'^{re.escape(new_email)}$', '$options': 'i'}
        })
        if existing:
            return jsonify({'message': f'Email "{new_email}" already exists'}), 409
        updates['email'] = new_email
    if 'userType' in data and data['userType'] in ('a', 'sa'):
        updates['userType'] = data['userType']
    if 'phone' in data:
        updates['phone'] = (data['phone'] or '').strip()
    if 'upiId' in data:
        updates['upiId'] = (data['upiId'] or '').strip()
    if data.get('password'):
        if len(data['password']) < 4:
            return jsonify({'message': 'Password must be at least 4 characters'}), 400
        updates['password'] = hash_password(data['password'])

    if updates:
        db.users.update_one({'_id': user_id}, {'$set': updates})
        db.activity_logs.insert_one({
            '_id': generate_activity_log_id(),
            'userId': current_user_id,
            'action': 'update_user',
            'details': f"Updated user {target.get('username')} ({user_id})",
            'timestamp': datetime.now(IST)
        })

    updated = db.users.find_one({'_id': user_id})
    return jsonify(_format_user(updated)), 200


@user_bp.route('/<user_id>', methods=['DELETE'])
@sa_required
def delete_user(current_user_id, current_user, user_id):
    if user_id == current_user_id:
        return jsonify({'message': 'You cannot delete your own account'}), 400

    db = get_db()
    target = db.users.find_one({'_id': user_id})
    if not target:
        return jsonify({'message': 'User not found'}), 404

    db.users.delete_one({'_id': user_id})
    db.activity_logs.insert_one({
        '_id': generate_activity_log_id(),
        'userId': current_user_id,
        'action': 'delete_user',
        'details': f"Deleted user {target.get('username')} ({user_id})",
        'timestamp': datetime.now(IST)
    })
    return jsonify({'message': 'User deleted successfully'}), 200


@user_bp.route('/me', methods=['PUT'])
@token_required
def update_profile(current_user_id):
    db = get_db()
    data = request.get_json() or {}

    updates = {}
    if 'displayName' in data:
        updates['displayName'] = data['displayName']
    if 'upiId' in data:
        updates['upiId'] = data['upiId']

    if updates:
        db.users.update_one({'_id': current_user_id}, {'$set': updates})

    user = db.users.find_one({'_id': current_user_id})
    return jsonify(_format_user(user)), 200
