import mysql.connector

def add_category_column():
    try:
        conn = mysql.connector.connect(
            host='localhost',
            user='root',
            password='',
            database='tabulation_sql'
        )
        cursor = conn.cursor()
        cursor.execute("ALTER TABLE criteria ADD COLUMN category VARCHAR(255)")
        conn.commit()
        print("Category column added successfully!")
    except mysql.connector.Error as err:
        print(f"Error: {err}")
    finally:
        if conn.is_connected():
            conn.close()

if __name__ == '__main__':
    add_category_column()
