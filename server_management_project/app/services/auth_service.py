from flask import session, request
from app.models.user import User
from app.models.activity_log import ActivityLog

class AuthService:
    @staticmethod
    def login(identifier, password):
        user = User.verify_credentials(identifier, password)
        if not user:
            return None, "Invalid username/email or password."
        if not user.is_active:
            return None, "This account has been deactivated. Please contact an administrator."

        # Establish session
        session.clear()
        session['user_id'] = user.id
        session['username'] = user.username
        session['email'] = user.email
        session['full_name'] = user.full_name
        session['role'] = user.role

        # Audit log
        ip = request.remote_addr if request else '127.0.0.1'
        ActivityLog.log(user.id, 'USER_LOGIN', f"User {user.username} logged in successfully.", ip)
        return user, None

    @staticmethod
    def logout():
        user_id = session.get('user_id')
        username = session.get('username')
        if user_id:
            ip = request.remote_addr if request else '127.0.0.1'
            ActivityLog.log(user_id, 'USER_LOGOUT', f"User {username} logged out.", ip)
        session.clear()

    @staticmethod
    def get_current_user():
        user_id = session.get('user_id')
        if user_id:
            return User.get_by_id(user_id)
        return None
