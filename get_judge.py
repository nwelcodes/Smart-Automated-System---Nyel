import mysql.connector

conn = mysql.connector.connect(
    host='localhost',
    user='root',
    password='',
    database='tabulation_mysqld',
    buffered=True
)
cursor = conn.cursor(dictionary=True)
cursor.execute("SELECT username, password FROM users WHERE role = 'judge' LIMIT 1")
user = cursor.fetchone()
conn.close()
if user:
    print(f"Username: {user['username']}, Password: {user['password']}")
else:
    print("No judge user found")
