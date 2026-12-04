# Restaurant Management System: run it and learn it

## Run it

1. Open `config.py` and replace `YOUR_MYSQL_PASSWORD` with the password you use in MySQL Workbench.
2. If you don't have the `RMS` database yet, run `database/rms.sql` in Workbench.
3. In a terminal in this folder, run:

   ```powershell
   .\venv\Scripts\python.exe app.py
   ```

4. Open http://127.0.0.1:5001. Press Ctrl+C in the terminal to stop the site.

## How the pieces fit

```
Browser  ── asks for /menu ──>  app.py  ── SELECT ──>  MySQL
Browser  <── finished HTML ──  app.py  <── rows ────  MySQL
```

| File | Its job |
|---|---|
| `database/rms.sql` | Your tables and sample data |
| `db.py` | Connects to MySQL and runs queries |
| `app.py` | Backend: decides which SQL runs for each URL |
| `templates/` | Frontend: HTML pages with gaps for the data |
| `static/style.css` | Frontend: colours and layout |
| `static/order.js` | Frontend: the live cart on the Take order page |

## Learn it in this order

### 1. Show data: the Menu page

In `app.py`, find `menu()`. It is two lines:

```python
items = fetch_all("SELECT * FROM MENU ORDER BY SLNO")
return render_template("menu.html", items=items)
```

Your SQL runs and the rows go to `menu.html` under the name `items`. There,
`{% for dish in items %}` repeats a table row for each dish, and `{{ dish.ITEM_NAME }}`
prints one value.

**Try it:** change `ORDER BY SLNO` to `ORDER BY PRICE DESC`, save, and reload the page.

### 2. Save data: the add form

In `menu_fields.html`, an input has `name="item_name"`. When you submit the form, Flask
receives it as `request.form["item_name"]`, and `add_menu_item()` runs an `INSERT`.

Notice the `%s` in the SQL:

```python
execute("INSERT INTO MENU (ITEM_NAME, CATEGORY, PRICE) VALUES (%s, %s, %s)", values)
```

**Never build SQL by joining text with `+` or an f-string.** Someone could type SQL into the
form and your database would run it. That attack is called SQL injection. With `%s`, whatever
they type is treated only as data.

### 3. Join tables: the bill

`ORDER_ITEMS` stores only a `MENU_ID`, so `bill()` uses a `JOIN` to get the dish name.

**Try it:** copy that query into Workbench and replace `%s` with `1`. You'll see exactly the rows
the page receives.

`LEFT JOIN CUSTOMERS` keeps orders that have no customer (walk-ins). A plain `JOIN` would hide them.

### 4. Put it together: placing an order

1. You click a dish. `order.js` adds it to `cart`, in the browser only.
2. You click **Place order**. `fetch("/api/orders")` sends the cart to Flask as JSON.
3. `create_order()` adds one row to `ORDERS` and one row per dish to `ORDER_ITEMS`.
4. `connection.commit()` saves everything together. If any step fails, nothing is saved.
5. Flask replies with the order number and `order.js` shows it.

**Watch it happen:** press F12 in the browser, open **Network**, and place an order. Click the
`orders` request to see what was sent and what came back.

## Find the mistake in the sample data

Two orders have a `TOTAL_AMOUNT` that doesn't match their dishes. This finds them:

```sql
SELECT O.ORDER_ID, O.TOTAL_AMOUNT, SUM(OI.QUANTITY * OI.ITEM_PRICE) AS REAL_TOTAL
FROM ORDERS O
JOIN ORDER_ITEMS OI ON OI.ORDER_ID = O.ORDER_ID
GROUP BY O.ORDER_ID, O.TOTAL_AMOUNT
HAVING O.TOTAL_AMOUNT <> REAL_TOTAL;
```

The website adds up the dishes itself, so its bills are correct. To correct the stored values too:

```sql
UPDATE ORDERS SET TOTAL_AMOUNT = 255 WHERE ORDER_ID = 3;
UPDATE ORDERS SET TOTAL_AMOUNT = 190 WHERE ORDER_ID = 7;
```

## Build these yourself

1. **Easy:** change the colours at the top of `style.css`.
2. **Easy:** show each customer's ID on the Customers page. The query already selects it.
3. **Medium:** let staff edit a customer. Copy the pattern of `edit_menu_item()` and `save_menu_item()`.
4. **Medium:** add a Reports page with the best-selling dishes. You'll need `SUM(QUANTITY)`,
   `GROUP BY` and a new template.
5. **Hard:** add a staff login. There isn't one yet, so keep this site on your own computer until
   you've built it.
