from app import app, get_db_connection
import unittest

class TestEditEvent(unittest.TestCase):
    def setUp(self):
        self.app = app.test_client()
        self.app.testing = True
        # Set up database with test data
        conn = get_db_connection()
        cursor = conn.cursor()
        # Create test event if not exists
        cursor.execute("INSERT IGNORE INTO events (id, title, description) VALUES (1, 'Test Event', 'Test Description')")
        # Create test user if not exists
        cursor.execute("INSERT IGNORE INTO users (id, name, username, password, role) VALUES (1, 'Admin', 'admin', 'hashedpass', 'admin')")
        conn.commit()
        conn.close()

    def test_edit_event_get(self):
        # Simulate login as admin
        with self.app:
            with self.app.session_transaction() as sess:
                sess['user_id'] = 1

            response = self.app.get('/edit_event/1')
            self.assertEqual(response.status_code, 200)
            self.assertIn(b'edit_event.html', response.data)

    def test_edit_event_post(self):
        # Simulate login as admin
        with self.app:
            with self.app.session_transaction() as sess:
                sess['user_id'] = 1

            # Test POST with sample data
            response = self.app.post('/edit_event/1', data={
                'title': 'Updated Event',
                'description': 'Updated Description'
            })
            self.assertEqual(response.status_code, 302)  # Redirect after success

if __name__ == '__main__':
    unittest.main()
