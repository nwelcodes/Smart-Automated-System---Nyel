from app import get_db_connection

conn = get_db_connection()
cursor = conn.cursor()
try:
    cursor.execute("ALTER TABLE events ADD COLUMN finalized BOOLEAN DEFAULT FALSE")
    conn.commit()
    print("Column 'finalized' added successfully.")
except Exception as e:
    print(f"Error: {e}")
finally:
    conn.close()
