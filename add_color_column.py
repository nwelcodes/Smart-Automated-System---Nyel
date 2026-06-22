import mysql.connector

def add_color_column():
    try:
        conn = mysql.connector.connect(
            host='localhost',
            user='root',
            password='',
            database='tabulation_mysqld'
        )
        cursor = conn.cursor()
        cursor.execute("ALTER TABLE contestants ADD COLUMN color VARCHAR(7) DEFAULT '#ffffff'")
        conn.commit()
        print("Color column added successfully")
    except mysql.connector.Error as err:
        print(f"Error: {err}")
    finally:
        if conn:
            conn.close()

if __name__ == '__main__':
    add_color_column()
