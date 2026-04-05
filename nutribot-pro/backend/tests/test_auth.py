"""
Authentication tests.
"""
import pytest
from app.models.user import User


def test_register_success(client):
    """Test successful user registration."""
    response = client.post('/api/v1/auth/register', json={
        'email': 'test@example.com',
        'password': 'TestPassword123',
        'first_name': 'Test',
        'last_name': 'User'
    })
    
    assert response.status_code == 201
    data = response.get_json()
    assert 'user' in data
    assert data['user']['email'] == 'test@example.com'


def test_register_duplicate_email(client):
    """Test registration with duplicate email."""
    # First registration
    client.post('/api/v1/auth/register', json={
        'email': 'test@example.com',
        'password': 'TestPassword123'
    })
    
    # Second registration with same email
    response = client.post('/api/v1/auth/register', json={
        'email': 'test@example.com',
        'password': 'TestPassword123'
    })
    
    assert response.status_code == 409


def test_login_success(client):
    """Test successful login."""
    # Register first
    client.post('/api/v1/auth/register', json={
        'email': 'test@example.com',
        'password': 'TestPassword123'
    })
    
    # Login
    response = client.post('/api/v1/auth/login', json={
        'email': 'test@example.com',
        'password': 'TestPassword123'
    })
    
    assert response.status_code == 200
    data = response.get_json()
    assert 'user' in data


def test_login_invalid_credentials(client):
    """Test login with invalid credentials."""
    response = client.post('/api/v1/auth/login', json={
        'email': 'test@example.com',
        'password': 'WrongPassword'
    })
    
    assert response.status_code == 401


def test_password_hashing(app):
    """Test password hashing functionality."""
    with app.app_context():
        user = User(email='test@example.com')
        user.set_password('TestPassword123')
        
        assert user.hashed_password != 'TestPassword123'
        assert user.check_password('TestPassword123') is True
        assert user.check_password('WrongPassword') is False
