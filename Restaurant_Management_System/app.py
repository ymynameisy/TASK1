"""Restaurant Management System: the Flask backend.

Every page follows the same pattern:
    1. @app.get / @app.post says which URL runs the function
    2. the function runs some SQL
    3. it returns an HTML page (render_template) or sends you to one (redirect)
"""

from decimal import Decimal, InvalidOperation

import mysql.connector
from flask import Flask, flash, jsonify, redirect, render_template, request, url_for
from mysql.connector import errorcode

import config
from db import execute, fetch_all, fetch_one, get_connection

app = Flask(__name__)
app.secret_key = config.SECRET_KEY


@app.template_filter("rupees")
def rupees(amount):
    """Lets templates write {{ item.PRICE|rupees }} to get ₹150.00"""
    return f"₹{amount:,.2f}"


# ---------------------------------------------------------------- TAKE ORDER

@app.get("/")
def take_order():
    items = fetch_all("SELECT * FROM MENU ORDER BY SLNO")
    customers = fetch_all("SELECT * FROM CUSTOMERS ORDER BY CUSTOMER_NAME")

    # Group the flat list of rows: {"Main Course": [row, row], "Bread": [row]}
    categories = {}
    for item in items:
        categories.setdefault(item["CATEGORY"] or "Other", []).append(item)

    return render_template("order.html", categories=categories, customers=customers)


@app.post("/api/orders")
def create_order():
    """Called by static/order.js. Receives JSON and answers with JSON."""
    data = request.get_json()
    customer_id = data.get("customer_id") or None  # None = walk-in customer
    cart = data.get("items") or []

    if not cart:
        return jsonify(error="Add at least one item to the order."), 400
    for line in cart:
        if type(line.get("quantity")) is not int or not 1 <= line["quantity"] <= 99:
            return jsonify(error="Quantity must be between 1 and 99."), 400

    # An order is several INSERTs. They share one connection and one commit,
    # so either all of them are saved or none are. That is a TRANSACTION.
    connection = get_connection()
    try:
        cursor = connection.cursor(dictionary=True)
        cursor.execute("INSERT INTO ORDERS (CUSTOMER_ID, ORDER_STATUS) VALUES (%s, 'Pending')",
                       (customer_id,))
        order_id = cursor.lastrowid  # the AUTO_INCREMENT id MySQL just created
        total = 0

        for line in cart:
            # Read the price from the database. Never trust a price sent by the
            # browser, because anyone can edit it there.
            cursor.execute("SELECT PRICE FROM MENU WHERE SLNO = %s AND AVAILABILITY = TRUE",
                           (line.get("menu_id"),))
            item = cursor.fetchone()
            if item is None:
                return jsonify(error="An item just sold out. Reload the page and try again."), 409

            cursor.execute(
                """INSERT INTO ORDER_ITEMS (ORDER_ID, MENU_ID, QUANTITY, ITEM_PRICE)
                   VALUES (%s, %s, %s, %s)""",
                (order_id, line["menu_id"], line["quantity"], item["PRICE"]),
            )
            total += item["PRICE"] * line["quantity"]

        cursor.execute("UPDATE ORDERS SET TOTAL_AMOUNT = %s WHERE ORDER_ID = %s",
                       (total, order_id))
        connection.commit()
    finally:
        connection.close()  # closing without a commit undoes everything above

    return jsonify(order_id=order_id, bill_url=url_for("bill", order_id=order_id)), 201


# ------------------------------------------------------------------- KITCHEN

@app.get("/kitchen")
def kitchen():
    rows = fetch_all(
        """SELECT O.ORDER_ID, O.ORDER_DATE, O.ORDER_STATUS,
                  C.CUSTOMER_NAME, M.ITEM_NAME, OI.QUANTITY
           FROM ORDERS O
           JOIN ORDER_ITEMS OI ON OI.ORDER_ID = O.ORDER_ID
           JOIN MENU M ON M.SLNO = OI.MENU_ID
           LEFT JOIN CUSTOMERS C ON C.CUSTOMER_ID = O.CUSTOMER_ID
           WHERE O.ORDER_STATUS IN ('Pending', 'Preparing')
           ORDER BY O.ORDER_DATE, O.ORDER_ID, OI.ORDER_ITEM_ID"""
    )

    # The JOIN gives one row per dish. The kitchen wants one ticket per order.
    tickets = {}
    for row in rows:
        ticket = tickets.setdefault(row["ORDER_ID"], {"order": row, "dishes": []})
        ticket["dishes"].append(row)

    return render_template("kitchen.html", tickets=list(tickets.values()))


@app.post("/orders/<int:order_id>/status")
def update_status(order_id):
    new_status = request.form["status"]
    if new_status not in ("Preparing", "Completed", "Cancelled"):
        flash("That is not a valid order status.", "error")
        return redirect(url_for("kitchen"))

    # The second condition stops an old browser tab from reopening a finished order.
    changed = execute(
        """UPDATE ORDERS SET ORDER_STATUS = %s
           WHERE ORDER_ID = %s AND ORDER_STATUS IN ('Pending', 'Preparing')""",
        (new_status, order_id),
    )
    if changed:
        flash(f"Order {order_id} is now {new_status.lower()}.", "success")
    else:
        flash(f"Order {order_id} was already updated.", "error")
    return redirect(url_for("kitchen"))


# ---------------------------------------------------------- ORDERS AND BILLS

@app.get("/orders")
def orders():
    rows = fetch_all(
        """SELECT O.ORDER_ID, O.ORDER_DATE, O.ORDER_STATUS, C.CUSTOMER_NAME,
                  COALESCE(SUM(OI.QUANTITY * OI.ITEM_PRICE), 0) AS TOTAL
           FROM ORDERS O
           LEFT JOIN CUSTOMERS C ON C.CUSTOMER_ID = O.CUSTOMER_ID
           LEFT JOIN ORDER_ITEMS OI ON OI.ORDER_ID = O.ORDER_ID
           GROUP BY O.ORDER_ID, O.ORDER_DATE, O.ORDER_STATUS, C.CUSTOMER_NAME
           ORDER BY O.ORDER_ID DESC"""
    )
    return render_template("orders.html", orders=rows)


@app.get("/orders/<int:order_id>/bill")
def bill(order_id):
    order = fetch_one(
        """SELECT O.*, C.CUSTOMER_NAME, C.PHONE
           FROM ORDERS O
           LEFT JOIN CUSTOMERS C ON C.CUSTOMER_ID = O.CUSTOMER_ID
           WHERE O.ORDER_ID = %s""",
        (order_id,),
    )
    if order is None:
        flash(f"There is no order {order_id}.", "error")
        return redirect(url_for("orders"))

    lines = fetch_all(
        """SELECT M.ITEM_NAME, OI.QUANTITY, OI.ITEM_PRICE,
                  OI.QUANTITY * OI.ITEM_PRICE AS LINE_TOTAL
           FROM ORDER_ITEMS OI
           JOIN MENU M ON M.SLNO = OI.MENU_ID
           WHERE OI.ORDER_ID = %s
           ORDER BY OI.ORDER_ITEM_ID""",
        (order_id,),
    )
    total = sum(line["LINE_TOTAL"] for line in lines)
    return render_template("bill.html", order=order, lines=lines, total=total)


# ---------------------------------------------------------------------- MENU
# The four basic database actions, known as CRUD: Create, Read, Update, Delete.

def read_menu_form():
    """Return (name, category, price) from the submitted form, or None if invalid."""
    name = request.form["item_name"].strip()
    category = request.form["category"].strip()
    try:
        price = Decimal(request.form["price"])
        price_ok = 0 < price < 100_000_000  # the most DECIMAL(10,2) can hold
    except InvalidOperation:
        price_ok = False

    # 20 and 52 are the VARCHAR sizes in the MENU table
    if not price_ok or not 1 <= len(name) <= 20 or not 1 <= len(category) <= 52:
        flash("Enter a name (up to 20 letters), a category and a price above 0.", "error")
        return None
    return name, category, price


@app.get("/menu")  # READ
def menu():
    items = fetch_all("SELECT * FROM MENU ORDER BY SLNO")
    return render_template("menu.html", items=items)


@app.post("/menu")  # CREATE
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


@app.post("/menu/<int:item_id>/edit")  # UPDATE
def save_menu_item(item_id):
    values = read_menu_form()
    if values is None:
        return redirect(url_for("edit_menu_item", item_id=item_id))
    execute("UPDATE MENU SET ITEM_NAME = %s, CATEGORY = %s, PRICE = %s WHERE SLNO = %s",
            (*values, item_id))
    flash(f"{values[0]} saved.", "success")
    return redirect(url_for("menu"))


@app.post("/menu/<int:item_id>/availability")  # UPDATE
def toggle_availability(item_id):
    execute("UPDATE MENU SET AVAILABILITY = NOT AVAILABILITY WHERE SLNO = %s", (item_id,))
    return redirect(url_for("menu"))


@app.post("/menu/<int:item_id>/delete")  # DELETE
def delete_menu_item(item_id):
    try:
        execute("DELETE FROM MENU WHERE SLNO = %s", (item_id,))
        flash("Menu item deleted.", "success")
    except mysql.connector.IntegrityError:
        # The FOREIGN KEY in ORDER_ITEMS protects dishes that old bills refer to.
        flash("Past orders include this item, so it can't be deleted. "
              "Mark it sold out instead.", "error")
    return redirect(url_for("menu"))


# ----------------------------------------------------------------- CUSTOMERS

@app.get("/customers")
def customers():
    rows = fetch_all(
        """SELECT C.CUSTOMER_ID, C.CUSTOMER_NAME, C.PHONE, C.EMAIL,
                  COUNT(O.ORDER_ID) AS ORDER_COUNT
           FROM CUSTOMERS C
           LEFT JOIN ORDERS O ON O.CUSTOMER_ID = C.CUSTOMER_ID
           GROUP BY C.CUSTOMER_ID, C.CUSTOMER_NAME, C.PHONE, C.EMAIL
           ORDER BY C.CUSTOMER_ID"""
    )
    return render_template("customers.html", customers=rows)


@app.post("/customers")
def add_customer():
    name = request.form["customer_name"].strip()
    # An empty box becomes NULL. UNIQUE allows many NULLs but only one "".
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


# -------------------------------------------------------------------- ERRORS

@app.errorhandler(mysql.connector.Error)
def database_error(error):
    """Runs when MySQL reports a problem that no route above handled."""
    app.logger.error("MySQL error: %s", error)
    fixes = {
        errorcode.ER_ACCESS_DENIED_ERROR:
            "MySQL rejected the username or password. Open config.py, enter the password "
            "you use in MySQL Workbench, save the file and reload this page.",
        errorcode.ER_BAD_DB_ERROR:
            "The RMS database doesn't exist yet. Run database/rms.sql in MySQL Workbench.",
        errorcode.CR_CONN_HOST_ERROR:
            "MySQL isn't running. Open the Windows Services app and start MySQL80.",
    }
    fix = fixes.get(error.errno, "Read the message below, then check the SQL in app.py.")
    if request.path.startswith("/api/"):
        return jsonify(error=str(error)), 500
    return render_template("db_error.html", error=error, fix=fix), 500


if __name__ == "__main__":
    # debug=True restarts the server whenever you save a Python file.
    app.run(debug=True, port=5001)
