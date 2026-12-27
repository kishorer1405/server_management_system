from flask import Blueprint, render_template, request, redirect, url_for, flash, session
from app.services.auth_service import AuthService

auth_bp = Blueprint('auth', __name__, url_prefix='')

@auth_bp.route('/login', methods=['GET', 'POST'])
def login():
    # If already logged in, redirect to respective dashboard
    if 'user_id' in session:
        if session.get('role') == 'ADMIN':
            return redirect(url_for('dashboard.admin_dashboard'))
        return redirect(url_for('dashboard.technician_dashboard'))

    if request.method == 'POST':
        identifier = request.form.get('identifier', '').strip()
        password = request.form.get('password', '').strip()

        if not identifier or not password:
            flash('Please enter both username/email and password.', 'warning')
            return render_template('auth/login.html')

        user, err = AuthService.login(identifier, password)
        if err:
            flash(err, 'danger')
            return render_template('auth/login.html')

        flash(f'Welcome back, {user.full_name}!', 'success')
        
        # Check for next URL parameter
        next_url = request.args.get('next')
        if next_url and next_url.startswith('/'):
            return redirect(next_url)

        if user.is_admin:
            return redirect(url_for('dashboard.admin_dashboard'))
        else:
            return redirect(url_for('dashboard.technician_dashboard'))

    return render_template('auth/login.html')

@auth_bp.route('/logout')
def logout():
    AuthService.logout()
    flash('You have been logged out successfully.', 'info')
    return redirect(url_for('auth.login'))
