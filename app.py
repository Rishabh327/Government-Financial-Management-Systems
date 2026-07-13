from flask import Flask, render_template, request, redirect, url_for, session, flash, jsonify, g
from flask_bcrypt import Bcrypt
import mysql.connector as mysql_connector
import re  # <-- Needed for password validation
import os

app = Flask(__name__)
app.secret_key = os.getenv('SECRET_KEY', 'dev-secret-key-change-me')

DB_CONFIG = {
    'host': os.getenv('MYSQL_HOST', 'localhost'),
    'user': os.getenv('MYSQL_USER', 'root'),
    'password': os.getenv('MYSQL_PASSWORD', ''),
    'database': os.getenv('MYSQL_DB', 'gfms'),
    'port': int(os.getenv('MYSQL_PORT', '3306')),
}


class MySQLCompat:
    @property
    def connection(self):
        if 'db_connection' not in g or not g.db_connection.is_connected():
            g.db_connection = mysql_connector.connect(**DB_CONFIG)
        return g.db_connection

    def connect(self):
        return mysql_connector.connect(**DB_CONFIG)


mysql = MySQLCompat()
bcrypt = Bcrypt(app)


@app.teardown_appcontext
def close_db_connection(exception):
    conn = g.pop('db_connection', None)
    if conn is not None and conn.is_connected():
        conn.close()

# ---------------------- PASSWORD VALIDATION FUNCTION ---------------------- #

def validate_password(password):
    if len(password) < 8:
        return "Password must be at least 8 characters long."
    if not re.search(r"[A-Z]", password):
        return "Password must include at least one uppercase letter."
    if not re.search(r"[a-z]", password):
        return "Password must include at least one lowercase letter."
    if not re.search(r"[0-9]", password):
        return "Password must include at least one number."
    if not re.search(r"[!@#$%^&*(),.?\":{}|<>]", password):
        return "Password must include at least one special character."
    return None

# ---------------------- ROUTES ---------------------- #

@app.route('/')
def home():
    return render_template('index.html')

# ---------------------- AUTH ---------------------- #

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']

        # Validate password
        error = validate_password(password)
        if error:
            flash(error, 'danger')
            return redirect(url_for('register'))

        hashed_password = bcrypt.generate_password_hash(password).decode('utf-8')

        try:
            cur = mysql.connection.cursor()
            cur.execute("INSERT INTO users (username, password) VALUES (%s, %s)", (username, hashed_password))
            mysql.connection.commit()
            cur.close()
            flash('Registration successful. Please log in.', 'success')
            return redirect(url_for('login'))
        except:
            flash('Username already exists or another error occurred.', 'danger')

    return render_template('register.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password_candidate = request.form['password']

        cur = mysql.connection.cursor()
        cur.execute("SELECT * FROM users WHERE username = %s", [username])
        user = cur.fetchone()
        cur.close()

        if user is None:
            flash('User not found.', 'danger')
        elif bcrypt.check_password_hash(user[2], password_candidate):
            session['loggedin'] = True
            session['username'] = user[1]
            session['user_id'] = user[0]
            flash('Login successful.', 'success')
            return redirect(url_for('dashboard'))
        else:
            flash('Incorrect password.', 'danger')

    return render_template('login.html')

@app.route('/add_transaction', methods=['GET', 'POST'])
def add_transaction_page():
    cursor = mysql.connection.cursor()

    # Fetch all budgets with department and city name (no departments table used)
    cursor.execute("""
        SELECT b.id, b.department, c.name AS city 
        FROM budgets b
        JOIN cities c ON b.city_id = c.id
    """)
    budgets = [(row[0], f"{row[1]} - {row[2]}") for row in cursor.fetchall()]

    if request.method == 'POST':
        budget_id = request.form['budget_id']
        purpose = request.form['purpose']
        amount = request.form['amount']
        date = request.form['date']

        if budget_id and purpose and amount and date:
            cursor.execute("""
                INSERT INTO transactions (budget_id, purpose, amount, date)
                VALUES (%s, %s, %s, %s)
            """, (budget_id, purpose, amount, date))
            mysql.connection.commit()

            # Fetch city_id for the selected budget_id
            cursor.execute("SELECT city_id FROM budgets WHERE id = %s", (budget_id,))
            city = cursor.fetchone()
            city_id = city[0] if city else None

            cursor.close()

            if city_id:
                return redirect(f"/transactions/city/{city_id}")
            else:
                return redirect('/dashboard')  # fallback if city_id not found

    cursor.close()
    return render_template("add_transaction.html", budgets=budgets)



@app.route('/logout')
def logout():
    session.clear()
    flash('You have been logged out.', 'info')
    return redirect(url_for('login'))

@app.route('/dashboard')
def dashboard():
    if 'loggedin' in session:
        username = session['username']
        cur = mysql.connection.cursor()
        cur.execute("SELECT * FROM users WHERE username = %s", [username])
        user = cur.fetchone()
        cur.close()

        if user:
            return render_template('dashboard.html', username=user[1])
        else:
            flash('User data not found.', 'danger')
            return redirect(url_for('login'))
    else:
        flash('Please log in to view this page.', 'warning')
        return redirect(url_for('login'))

@app.route('/view_budgets', methods=['GET', 'POST'])
def view_budgets():
    selected_state_id = ""
    selected_city_id = ""
    states = []
    cities = []
    budgets = []

    conn = mysql.connection  # assign the connection here explicitly
    cursor = conn.cursor()

    try:
        # Fetch all unique states and cities used in budgets
        cursor.execute("""
            SELECT DISTINCT s.id, s.name 
            FROM states s 
            JOIN budgets b ON s.id = b.state_id
        """)
        states = cursor.fetchall()

        if request.method == 'POST':
            selected_state_id = request.form['state_id']
            selected_city_id = request.form['city_id']

            # Fetch cities matching selected state and used in budgets
            cursor.execute("""
                SELECT DISTINCT c.id, c.name 
                FROM cities c 
                JOIN budgets b ON c.id = b.city_id
                WHERE c.state_id = %s
            """, (selected_state_id,))
            cities = cursor.fetchall()

            # Fetch budgets for selected city
            cursor.execute("""
                SELECT b.id, b.department, b.amount, b.fiscal_year, b.description, s.name, c.name
                FROM budgets b
                JOIN states s ON b.state_id = s.id
                JOIN cities c ON b.city_id = c.id
                WHERE b.state_id = %s AND b.city_id = %s
            """, (selected_state_id, selected_city_id))
            budgets = cursor.fetchall()
    finally:
        cursor.close()

    return render_template('view_budgets.html', 
                           states=states, 
                           cities=cities, 
                           selected_state_id=selected_state_id,
                           selected_city_id=selected_city_id,
                           budgets=budgets)



@app.route('/add_budget', methods=['GET', 'POST'])
def add_budget():
    cursor = mysql.connection.cursor()

    if request.method == 'POST':
        department = request.form['department']
        amount = request.form['amount']
        fiscal_year = request.form['fiscal_year']
        description = request.form['description']
        state_id = request.form['state_id']
        city_id = request.form['city_id']

        cursor.execute("""
            INSERT INTO budgets (department, amount, fiscal_year, description, state_id, city_id)
            VALUES (%s, %s, %s, %s, %s, %s)
        """, (department, amount, fiscal_year, description, state_id, city_id))
        mysql.connection.commit()
        return redirect(url_for('view_budgets'))  # better than redirecting to the same form again

    cursor.execute("SELECT id, name FROM states ORDER BY name")
    states = cursor.fetchall()

    return render_template('add_budget.html', states=states)


@app.route('/transactions/city/<int:city_id>')
def city_transactions(city_id):
    if 'user_id' not in session:
        return redirect('/login')

    cursor = mysql.connection.cursor()
    cursor.execute("""
        SELECT t.*, b.department, b.city_id, c.name AS city
        FROM transactions t
        JOIN budgets b ON t.budget_id = b.id
        JOIN cities c ON b.city_id = c.id
        WHERE b.city_id = %s
        ORDER BY t.date DESC
    """, (city_id,))
    transactions = cursor.fetchall()
    cursor.close()

    return render_template('transactions.html', transactions=transactions, city_id=city_id, show_add_form=False)



@app.route('/transactions')
def transactions():
    if 'user_id' in session:
        user_id = session['user_id']
        conn = mysql.connect()
        cursor = conn.cursor()
        cursor.execute("SELECT * FROM transactions WHERE user_id = %s", (user_id,))
        transactions = cursor.fetchall()
        cursor.close()
        conn.close()
        return render_template('transactions.html', transactions=transactions)
    else:
        return redirect('/login')

@app.route('/budget/<int:budget_id>/budget_transactions')
def budget_transactions(budget_id):
    if 'user_id' not in session:
        return redirect('/login')

    cursor = mysql.connection.cursor()
    cursor.execute("SELECT * FROM transactions WHERE budget_id = %s", (budget_id,))
    transactions = cursor.fetchall()
    cursor.close()

    # Pass a flag to disable the add form
    return render_template('transactions.html', transactions=transactions, budget_id=budget_id, show_add_form=False)


@app.route('/add_transaction/<int:budget_id>', methods=['GET', 'POST'])
def add_transaction(budget_id):
    if 'loggedin' not in session:
        flash('Please log in to add transactions.', 'warning')
        return redirect(url_for('login'))

    if request.method == 'POST':
        purpose = request.form['purpose']
        amount = request.form['amount']
        date = request.form['date']

        cur = mysql.connection.cursor()
        cur.execute("""
            INSERT INTO transactions (budget_id, purpose, amount, date)
            VALUES (%s, %s, %s, %s)
        """, (budget_id, purpose, amount, date))
        mysql.connection.commit()
        cur.close()

        flash('Transaction added successfully!', 'success')
        return redirect(url_for('budget_detail', budget_id=budget_id))

    # For GET request, show a form to add transaction
    return render_template('add_transaction.html', budget_id=budget_id)


@app.route('/edit_budget/<int:budget_id>', methods=['GET', 'POST'])
def edit_budget(budget_id):
    if 'loggedin' not in session:
        flash('Please log in to access this page.', 'warning')
        return redirect(url_for('login'))

    cur = mysql.connection.cursor()
    if request.method == 'POST':
        department = request.form['department']
        amount = request.form['amount']
        fiscal_year = request.form['fiscal_year']
        description = request.form['description']

        cur.execute('''
            UPDATE budgets
            SET department = %s, amount = %s, fiscal_year = %s, description = %s
            WHERE id = %s
        ''', (department, amount, fiscal_year, description, budget_id))
        mysql.connection.commit()
        cur.close()
        flash('Budget updated successfully!', 'success')
        return redirect(url_for('view_budgets'))

    cur.execute('SELECT * FROM budgets WHERE id = %s', (budget_id,))
    budget = cur.fetchone()
    cur.close()

    if budget:
        return render_template('edit_budget.html', budget=budget)
    else:
        return "Budget not found", 404

@app.route('/delete_budget/<int:budget_id>', methods=['POST'])
def delete_budget(budget_id):
    if 'loggedin' not in session:
        flash('Please log in to perform this action.', 'warning')
        return redirect(url_for('login'))

    cur = mysql.connection.cursor()
    cur.execute('DELETE FROM budgets WHERE id = %s', (budget_id,))
    mysql.connection.commit()
    cur.close()

    flash('Budget deleted successfully!', 'info')
    return redirect(url_for('view_budgets'))

@app.route('/budget/<int:budget_id>')
def budget_detail(budget_id):
    cur = mysql.connection.cursor()
    # Fetch budget details
    cur.execute("""
        SELECT b.id, b.department, b.amount, b.fiscal_year, b.description, s.name as state_name, c.name as city_name
        FROM budgets b
        JOIN states s ON b.state_id = s.id
        JOIN cities c ON b.city_id = c.id
        WHERE b.id = %s
    """, (budget_id,))
    budget = cur.fetchone()

    if not budget:
        cur.close()
        flash("Budget not found.", "danger")
        return redirect(url_for('view_budgets'))

    # Fetch transactions for this budget
    cur.execute("SELECT id, purpose, amount, date FROM transactions WHERE budget_id = %s", (budget_id,))
    transactions = cur.fetchall()
    cur.close()

    return render_template("budget_detail.html", budget=budget, transactions=transactions)


@app.route('/get_cities/<int:state_id>')
@app.route('/api/get_cities/<int:state_id>')
def get_cities(state_id):
    try:
        cursor = mysql.connection.cursor()
        cursor.execute("SELECT id, name FROM cities WHERE state_id = %s", (state_id,))
        city_data = cursor.fetchall()
        cursor.close()

        # Convert tuple list to list of dictionaries
        cities = [{'id': c[0], 'name': c[1]} for c in city_data]
        return jsonify(cities)
    except mysql_connector.Error:
        return jsonify({'error': 'Unable to load cities right now. Please try again.'}), 500




if __name__ == '__main__':
    app.run(
        host='0.0.0.0',
        port=int(os.getenv('PORT', '5000')),
        debug=os.getenv('FLASK_DEBUG', 'false').lower() == 'true'
    )
