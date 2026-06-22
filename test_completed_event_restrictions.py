from app import app, get_db_connection
import unittest

class TestCompletedEventRestrictions(unittest.TestCase):
    def setUp(self):
        self.app = app.test_client()
        self.app.testing = True
        # Set up database with test data
        conn = get_db_connection()
        cursor = conn.cursor()
        # Create test event
        cursor.execute("INSERT IGNORE INTO events (id, title, description, status) VALUES (999, 'Test Completed Event', 'Test Description', 'completed')")
        # Create test user
        cursor.execute("INSERT IGNORE INTO users (id, name, username, password, role) VALUES (999, 'Test Admin', 'testadmin', 'hashedpass', 'admin')")
        # Create test contestant
        cursor.execute("INSERT IGNORE INTO contestants (id, name, team_name, contestant_number, age, event_id) VALUES (999, 'Test Contestant', 'Test Team', '001', 20, 999)")
        conn.commit()
        conn.close()

    def tearDown(self):
        # Clean up test data
        conn = get_db_connection()
        cursor = conn.cursor()
        cursor.execute("DELETE FROM contestants WHERE event_id = 999")
        cursor.execute("DELETE FROM events WHERE id = 999")
        cursor.execute("DELETE FROM users WHERE id = 999")
        conn.commit()
        conn.close()

    def test_add_contestant_completed_event(self):
        """Test that adding contestant to completed event is blocked"""
        with self.app:
            with self.app.session_transaction() as sess:
                sess['user_id'] = 999

            response = self.app.post('/add_contestant', data={
                'name': 'New Contestant',
                'team_name': 'New Team',
                'contestant_number': '002',
                'age': '21',
                'motto': 'Test Motto',
                'color': 'Blue',
                'event_id': '999'
            })
            self.assertEqual(response.status_code, 302)  # Redirect due to flash message
            # Check that contestant was not added
            conn = get_db_connection()
            cursor = conn.cursor(dictionary=True)
            cursor.execute("SELECT COUNT(*) as count FROM contestants WHERE event_id = 999 AND name = 'New Contestant'")
            result = cursor.fetchone()
            conn.close()
            self.assertEqual(result['count'], 0)

    def test_edit_contestant_completed_event(self):
        """Test that editing contestant in completed event is blocked"""
        with self.app:
            with self.app.session_transaction() as sess:
                sess['user_id'] = 999

            response = self.app.post('/edit_contestant/999', data={
                'name': 'Edited Contestant',
                'team_name': 'Edited Team',
                'contestant_number': '001',
                'age': '21',
                'motto': 'Edited Motto',
                'color': 'Red'
            })
            self.assertEqual(response.status_code, 302)  # Redirect due to flash message
            # Check that contestant was not edited
            conn = get_db_connection()
            cursor = conn.cursor(dictionary=True)
            cursor.execute("SELECT name FROM contestants WHERE id = 999")
            result = cursor.fetchone()
            conn.close()
            self.assertEqual(result['name'], 'Test Contestant')  # Should remain unchanged

    def test_delete_contestant_completed_event(self):
        """Test that deleting contestant from completed event is blocked"""
        with self.app:
            with self.app.session_transaction() as sess:
                sess['user_id'] = 999

            response = self.app.get('/delete_contestant/999')
            self.assertEqual(response.status_code, 302)  # Redirect due to flash message
            # Check that contestant was not deleted
            conn = get_db_connection()
            cursor = conn.cursor(dictionary=True)
            cursor.execute("SELECT COUNT(*) as count FROM contestants WHERE id = 999")
            result = cursor.fetchone()
            conn.close()
            self.assertEqual(result['count'], 1)  # Should still exist

if __name__ == '__main__':
    unittest.main()
