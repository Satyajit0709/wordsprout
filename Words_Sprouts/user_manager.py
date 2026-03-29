#!/usr/bin/env python3
"""
WordSprout User Management Script
Usage: python user_manager.py add <username> <password> <name>
       python user_manager.py list
"""

import boto3
import hashlib
import sys
import uuid
from datetime import date

# Initialize DynamoDB
dynamodb = boto3.resource('dynamodb', region_name='ap-southeast-1')
users_table = dynamodb.Table('wordsprout_users')

def hash_password(password):
    """Hash password using SHA-256"""
    return hashlib.sha256(password.encode()).hexdigest()

def add_user(username, password, name):
    """Add a new user to the system"""
    try:
        user_id = str(uuid.uuid4())
        hashed_password = hash_password(password)
        
        # Check if user already exists
        try:
            response = users_table.get_item(Key={'username': username})
            if 'Item' in response:
                print(f"❌ Error: Username '{username}' already exists!")
                return False
        except Exception as e:
            print(f"❌ Error checking existing user: {e}")
            return False
        
        # Create new user
        users_table.put_item(
            Item={
                'username': username,
                'user_id': user_id,
                'password': hashed_password,
                'name': name,
                'created_date': str(date.today()),
                'total_words_learned': 0
            }
        )
        
        print(f"✅ User created successfully!")
        print(f"   Username: {username}")
        print(f"   Name: {name}")
        print(f"   User ID: {user_id}")
        return True
        
    except Exception as e:
        print(f"❌ Error creating user: {e}")
        return False

def list_users():
    """List all users in the system"""
    try:
        response = users_table.scan()
        users = response['Items']
        
        if not users:
            print("📝 No users found in the system.")
            return
        
        print(f"📝 Found {len(users)} users:")
        print("-" * 80)
        print(f"{'Username':<15} {'Name':<20} {'Created':<12} {'Words Learned':<15}")
        print("-" * 80)
        
        for user in users:
            username = user.get('username', 'N/A')
            name = user.get('name', 'N/A')
            created = user.get('created_date', 'N/A')
            words_learned = user.get('total_words_learned', 0)
            
            print(f"{username:<15} {name:<20} {created:<12} {words_learned:<15}")
        
    except Exception as e:
        print(f"❌ Error listing users: {e}")

def main():
    if len(sys.argv) < 2:
        print("Usage:")
        print("  python user_manager.py add <username> <password> <name>")
        print("  python user_manager.py list")
        sys.exit(1)
    
    command = sys.argv[1].lower()
    
    if command == 'add':
        if len(sys.argv) != 5:
            print("Usage: python user_manager.py add <username> <password> <name>")
            sys.exit(1)
        
        username = sys.argv[2]
        password = sys.argv[3]
        name = sys.argv[4]
        
        if len(password) < 4:
            print("❌ Password must be at least 4 characters long!")
            sys.exit(1)
        
        add_user(username, password, name)
    
    elif command == 'list':
        list_users()
    
    else:
        print(f"❌ Unknown command: {command}")
        print("Available commands: add, list")
        sys.exit(1)

if __name__ == "__main__":
    main()