import mysql.connector
import bcrypt

# Database connection
def get_db_connection():
    return mysql.connector.connect(
        host='localhost',
        user='root',
        password='',
        database='tabulation_sql'
    )

def create_tables():
    conn = get_db_connection()
    cursor = conn.cursor()

    # Create events table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS events (
            id INT AUTO_INCREMENT PRIMARY KEY,
            title VARCHAR(255) NOT NULL,
            description TEXT,
            status ENUM('enabled', 'disabled', 'on-going', 'completed') DEFAULT 'disabled',
            finalized BOOLEAN DEFAULT FALSE,
            criteria_finalized BOOLEAN DEFAULT FALSE,
            voting_locked BOOLEAN DEFAULT FALSE
        )
    """)

    # Add voting_locked column if it doesn't exist (for existing tables)
    try:
        cursor.execute("ALTER TABLE events ADD COLUMN voting_locked BOOLEAN DEFAULT FALSE")
    except mysql.connector.Error as err:
        if err.errno != 1060:  # Column already exists
            raise

    # Create users table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INT AUTO_INCREMENT PRIMARY KEY,
            name VARCHAR(255) NOT NULL,
            username VARCHAR(255) UNIQUE NOT NULL,
            password VARCHAR(255) NOT NULL,
            role ENUM('admin', 'staff', 'judge') NOT NULL,
            event_id INT,
            FOREIGN KEY (event_id) REFERENCES events(id)
        )
    """)

    # Create contestants table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS contestants (
            id INT AUTO_INCREMENT PRIMARY KEY,
            name VARCHAR(255) NOT NULL,
            team_name VARCHAR(255),
            contestant_number VARCHAR(255),
            age INT,
            motto TEXT,
            picture VARCHAR(255),
            event_id INT,
            FOREIGN KEY (event_id) REFERENCES events(id)
        )
    """)

    # Create criteria table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS criteria (
            id INT AUTO_INCREMENT PRIMARY KEY,
            name VARCHAR(255) NOT NULL,
            weight DECIMAL(5,2) NOT NULL,
            category VARCHAR(255),
            event_id INT,
            FOREIGN KEY (event_id) REFERENCES events(id)
        )
    """)

    # Create votes table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS votes (
            judge_id INT NOT NULL,
            contestant_id INT NOT NULL,
            criterion_id INT NOT NULL,
            score DECIMAL(5,2) NOT NULL,
            event_id INT,
            PRIMARY KEY (judge_id, contestant_id, criterion_id, event_id),
            FOREIGN KEY (judge_id) REFERENCES users(id) ON DELETE CASCADE,
            FOREIGN KEY (contestant_id) REFERENCES contestants(id) ON DELETE CASCADE,
            FOREIGN KEY (criterion_id) REFERENCES criteria(id) ON DELETE CASCADE,
            FOREIGN KEY (event_id) REFERENCES events(id)
        )
    """)

    # Create settings table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS settings (
            id INT AUTO_INCREMENT PRIMARY KEY,
            voting_locked BOOLEAN DEFAULT FALSE,
            finalized BOOLEAN DEFAULT FALSE,
            current_event_id INT,
            FOREIGN KEY (current_event_id) REFERENCES events(id)
        )
    """)

    # Alter events table to update enum if necessary
    cursor.execute("ALTER TABLE events MODIFY COLUMN status ENUM('enabled', 'disabled', 'on-going', 'completed') DEFAULT 'disabled'")
    # Update existing statuses
    cursor.execute("UPDATE events SET status = 'enabled' WHERE status = 'active'")
    cursor.execute("UPDATE events SET status = 'disabled' WHERE status = 'inactive'")

    # Insert default settings if not exists
    cursor.execute("INSERT IGNORE INTO settings (id) VALUES (1)")

    # Insert default users if not exists
    hashed_admin = bcrypt.hashpw('admin123'.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')
    hashed_staff = bcrypt.hashpw('staff123'.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')
    hashed_judge = bcrypt.hashpw('judge123'.encode('utf-8'), bcrypt.gensalt()).decode('utf-8')
    users = [
        ('Admin User', 'admin', hashed_admin, 'admin'),
        ('Staff User', 'staff', hashed_staff, 'staff'),
        ('Judge User', 'judge', hashed_judge, 'judge')
    ]
    cursor.executemany("INSERT IGNORE INTO users (name, username, password, role) VALUES (%s, %s, %s, %s)", users)

    # Create activity_logs table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS activity_logs (
            id INT AUTO_INCREMENT PRIMARY KEY,
            user_id INT,
            action TEXT,
            timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
        )
    """)

    # Create judge_finalizations table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS judge_finalizations (
            judge_id INT NOT NULL,
            event_id INT NOT NULL,
            finalized BOOLEAN DEFAULT FALSE,
            finalized_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
            PRIMARY KEY (judge_id, event_id),
            FOREIGN KEY (judge_id) REFERENCES users(id) ON DELETE CASCADE,
            FOREIGN KEY (event_id) REFERENCES events(id) ON DELETE CASCADE
        )
    """)

    # Create event_judges table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS event_judges (
            id INT AUTO_INCREMENT PRIMARY KEY,
            event_id INT NOT NULL,
            judge_id INT NOT NULL,
            FOREIGN KEY (event_id) REFERENCES events(id) ON DELETE CASCADE,
            FOREIGN KEY (judge_id) REFERENCES users(id) ON DELETE CASCADE,
            UNIQUE KEY unique_event_judge (event_id, judge_id)
        )
    """)

    conn.commit()
    conn.close()
    print("Tables created successfully!")

if __name__ == '__main__':
    create_tables()
