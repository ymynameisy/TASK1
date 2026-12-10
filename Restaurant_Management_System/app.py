from decimal import Decimal, InvalidOperation

import mysql.connector
from flask import Flask, flash, jsonify, redirect, render_template, request, url_for

import config
from db import execute, fetch_all, fetch_one, get_connection

app = Flask(__name__)
app.secret_key = config.SECRET_KEY

STATUSES = ["Preparing", "Completed", "Cancelled"]


@app.template_filter("rupees")
def rupees(amount):
    return f"₹{amount:,.2f}"


# Take order page

@app.get("/")
def take_order():
    items = fetch_all("SELECT * FROM MENU ORDER BY SLNO")
    customers = fetch_all("SELECT * FROM CUSTOMERS ORDER BY CUSTOMER_NAME")

    categories = {}
    for item in items:
        category = item["CATEGORY"] or "Other"
        if category not in categories:
            categories[category] = []
        categories[category].append(item)

    return render_template("order.html", categories=categories, customers=customers)


@app.post("/api/orders")
def create_order():
    data = request.get_json()
    customer_id = data.get("customer_id") or None
    cart = data.get("items", [])

    if len(cart) == 0:
        return jsonify(error="Add at least one item to the order."), 400
    for line in cart:
        qty = line.get("quantity")
        if not isinstance(qty, int) or qty < 1 or qty > 99:
            return jsonify(error="Quantity must be between 1 and 99."), 400

    # all inserts use one connection so a failed order doesn't get half saved
    conn = get_connection()
    try:
        cur = conn.cursor(dictionary=True)
        cur.execute("INSERT INTO ORDERS (CUSTOMER_ID, ORDER_STATUS) VALUES (%s, 'Pending')",
                    (customer_id,))
        order_id = cur.lastrowid
        total = 0

        for line in cart:
            # price comes from the db, not from the browser
            cur.execute("SELECT PRICE FROM MENU WHERE SLNO = %s AND AVAILABILITY = TRUE",
                        (line.get("menu_id"),))
            item = cur.fetchone()
            if item is None:
                return jsonify(error="An item just sold out. Reload the page and try again."), 409

            cur.execute("INSERT INTO ORDER_ITEMS (ORDER_ID, MENU_ID, QUANTITY, ITEM_PRICE) "
                        "VALUES (%s, %s, %s, %s)",
                        (order_id, line["menu_id"], line["quantity"], item["PRICE"]))
            total += item["PRICE"] * line["quantity"]

        cur.execute("UPDATE ORDERS SET TOTAL_AMOUNT = %s WHERE ORDER_ID = %s", (total, order_id))
        conn.commit()
    finally:
        conn.close()

    return jsonify(order_id=order_id, bill_url=url_for("bill", order_id=order_id)), 201


# Kitchen

@app.get("/kitchen")
def kitchen():
    rows = fetch_all("""
        SELECT O.ORDER_ID, O.ORDER_DATE, O.ORDER_STATUS, C.CUSTOMER_NAME,
               M.ITEM_NAME, OI.QUANTITY
        FROM ORDERS O
        JOIN ORDER_ITEMS OI ON OI.ORDER_ID = O.ORDER_ID
        JOIN MENU M ON M.SLNO = OI.MENU_ID
        LEFT JOIN CUSTOMERS C ON C.CUSTOMER_ID = O.CUSTOMER_ID
        WHERE O.ORDER_STATUS IN ('Pending', 'Preparing')
        ORDER BY O.ORDER_DATE, O.ORDER_ID, OI.ORDER_ITEM_ID
    """)

    # one row per dish -> one ticket per order
    tickets = {}
    for row in rows:
        if row["ORDER_ID"] not in tickets:
            tickets[row["ORDER_ID"]] = {"order": row, "dishes": []}
        tickets[row["ORDER_ID"]]["dishes"].append(row)

    pending = [t for t in tickets.values() if t["order"]["ORDER_STATUS"].title() == "Pending"]
    preparing = [t for t in tickets.values() if t["order"]["ORDER_STATUS"].title() == "Preparing"]
    return render_template("kitchen.html", pending=pending, preparing=preparing)


@app.post("/orders/<int:order_id>/status")
def update_status(order_id):
    status = request.form["status"]
    if status not in STATUSES:
        flash("That is not a valid order status.", "error")
        return redirect(url_for("kitchen"))

    # only open orders can change, so an old tab can't reopen a finished one
    changed = execute("UPDATE ORDERS SET ORDER_STATUS = %s "
                      "WHERE ORDER_ID = %s AND ORDER_STATUS IN ('Pending', 'Preparing')",
                      (status, order_id))
    if changed:
        flash(f"Order {order_id} is now {status.lower()}.", "success")
    else:
        flash(f"Order {order_id} was already updated.", "error")
    return redirect(url_for("kitchen"))


# Orders and bills

@app.get("/orders")
def orders():
    rows = fetch_all("""
        SELECT O.ORDER_ID, O.ORDER_DATE, O.ORDER_STATUS, C.CUSTOMER_NAME,
               COALESCE(SUM(OI.QUANTITY * OI.ITEM_PRICE), 0) AS TOTAL
        FROM ORDERS O
        LEFT JOIN CUSTOMERS C ON C.CUSTOMER_ID = O.CUSTOMER_ID
        LEFT JOIN ORDER_ITEMS OI ON OI.ORDER_ID = O.ORDER_ID
        GROUP BY O.ORDER_ID, O.ORDER_DATE, O.ORDER_STATUS, C.CUSTOMER_NAME
        ORDER BY O.ORDER_ID DESC
    """)
    return render_template("orders.html", orders=rows)


@app.get("/orders/<int:order_id>/bill")
def bill(order_id):
    order = fetch_one("""
        SELECT O.*, C.CUSTOMER_NAME, C.PHONE
        FROM ORDERS O
        LEFT JOIN CUSTOMERS C ON C.CUSTOMER_ID = O.CUSTOMER_ID
        WHERE O.ORDER_ID = %s
    """, (order_id,))
    if order is None:
        flash(f"There is no order {order_id}.", "error")
        return redirect(url_for("orders"))

    lines = fetch_all("""
        SELECT M.ITEM_NAME, OI.QUANTITY, OI.ITEM_PRICE,
               OI.QUANTITY * OI.ITEM_PRICE AS LINE_TOTAL
        FROM ORDER_ITEMS OI
        JOIN MENU M ON M.SLNO = OI.MENU_ID
        WHERE OI.ORDER_ID = %s
        ORDER BY OI.ORDER_ITEM_ID
    """, (order_id,))

    total = 0
    for line in lines:
        total += line["LINE_TOTAL"]
    return render_template("bill.html", order=order, lines=lines, total=total)


# Menu

def read_menu_form():
    name = request.form["item_name"].strip()
    category = request.form["category"].strip()
    try:
        price = Decimal(request.form["price"])
        valid_price = 0 < price < 100000000  # DECIMAL(10,2) limit
    except InvalidOperation:
        valid_price = False

    # same lengths as the VARCHAR columns
    if not valid_price or not name or len(name) > 20 or not category or len(category) > 52:
        flash("Enter a name (up to 20 letters), a category and a price above 0.", "error")
        return None
    return name, category, price


@app.get("/menu")
def menu():
    items = fetch_all("SELECT * FROM MENU ORDER BY SLNO")
    return render_template("menu.html", items=items)


@app.post("/menu")
def add_menu_item():
    values = read_menu_form()
    if values:
        execute("INSERT INTO MENU (ITEM_NAME, CATEGORY, PRICE) VALUES (%s, %s, %s)", values)
        flash(f"{values[0]} added to the menu.", "success")
    return redirect(url_for("menu"))


@app.get("/menu/<int:item_id>/edit")
def edit_menu_item(item_id):
    item = fetch_one("SELECT * FROM MENU WHERE SLNO = %s", (item_id,))
    if item is None:
        flash("That menu item no longer exists.", "error")
        return redirect(url_for("menu"))
    return render_template("menu_edit.html", item=item)


@app.post("/menu/<int:item_id>/edit")
def save_menu_item(item_id):
    values = read_menu_form()
    if values is None:
        return redirect(url_for("edit_menu_item", item_id=item_id))

    name, category, price = values
    execute("UPDATE MENU SET ITEM_NAME = %s, CATEGORY = %s, PRICE = %s WHERE SLNO = %s",
            (name, category, price, item_id))
    flash(f"{name} saved.", "success")
    return redirect(url_for("menu"))


@app.post("/menu/<int:item_id>/availability")
def toggle_availability(item_id):
    execute("UPDATE MENU SET AVAILABILITY = NOT AVAILABILITY WHERE SLNO = %s", (item_id,))
    return redirect(url_for("menu"))


@app.post("/menu/<int:item_id>/delete")
def delete_menu_item(item_id):
    try:
        execute("DELETE FROM MENU WHERE SLNO = %s", (item_id,))
        flash("Menu item deleted.", "success")
    except mysql.connector.IntegrityError:
        # ORDER_ITEMS still points to this item (foreign key)
        flash("Past orders include this item, so it can't be deleted. "
              "Mark it sold out instead.", "error")
    return redirect(url_for("menu"))


# Customers

@app.get("/customers")
def customers():
    rows = fetch_all("""
        SELECT C.CUSTOMER_ID, C.CUSTOMER_NAME, C.PHONE, C.EMAIL,
               COUNT(O.ORDER_ID) AS ORDER_COUNT
        FROM CUSTOMERS C
        LEFT JOIN ORDERS O ON O.CUSTOMER_ID = C.CUSTOMER_ID
        GROUP BY C.CUSTOMER_ID, C.CUSTOMER_NAME, C.PHONE, C.EMAIL
        ORDER BY C.CUSTOMER_ID
    """)
    return render_template("customers.html", customers=rows)


@app.post("/customers")
def add_customer():
    name = request.form["customer_name"].strip()
    # save blanks as NULL, otherwise UNIQUE blocks a second empty phone/email
    phone = request.form["phone"].strip() or None
    email = request.form["email"].strip() or None

    if not name:
        flash("Enter the customer's name.", "error")
        return redirect(url_for("customers"))

    try:
        execute("INSERT INTO CUSTOMERS (CUSTOMER_NAME, PHONE, EMAIL) VALUES (%s, %s, %s)",
                (name, phone, email))
        flash(f"{name} added.", "success")
    except mysql.connector.IntegrityError:
        flash("Another customer already has that phone number or email.", "error")
    return redirect(url_for("customers"))


@app.errorhandler(mysql.connector.Error)
def database_error(error):
    app.logger.error("MySQL error: %s", error)

    if error.errno == 1045:
        fix = "Wrong MySQL username or password. Check config.py."
    elif error.errno == 1049:
        fix = "The RMS database doesn't exist yet. Run database/rms.sql in MySQL Workbench."
    elif error.errno == 2003:
        fix = "Can't reach MySQL. Start the MySQL80 service and try again."
    else:
        fix = "Something went wrong with the database query."

    if request.path.startswith("/api/"):
        return jsonify(error=str(error)), 500
    return render_template("db_error.html", error=error, fix=fix), 500


if __name__ == "__main__":
    app.run(debug=True, port=5001)
