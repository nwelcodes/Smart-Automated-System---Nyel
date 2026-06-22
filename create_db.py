import mysql.connector

def create_database():
    # Connect without specifying database
    conn = mysql.connector.connect(
        host='localhost',
        user='root',
        password=''
    )
    cursor = conn.cursor()
    cursor.execute("DROP DATABASE IF EXISTS tabulation_sql")
    cursor.execute("CREATE DATABASE tabulation_sql")
    conn.commit()
    conn.close()
    print("Database 'tabulation_sql' created successfully!")

if __name__ == '__main__':
    create_database()
