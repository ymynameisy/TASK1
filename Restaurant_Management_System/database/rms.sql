-- Restaurant Management System: full database script.
-- Run this once in MySQL Workbench. If you already have the RMS schema, skip it.

CREATE SCHEMA RMS;
USE RMS;

-- TABLE 1: MENU
CREATE TABLE MENU(
SLNO INT PRIMARY KEY AUTO_INCREMENT,
ITEM_NAME VARCHAR(20) NOT NULL,
CATEGORY VARCHAR(52),
PRICE DECIMAL(10,2) NOT NULL,
AVAILABILITY BOOLEAN DEFAULT TRUE
);

-- TABLE 2: CUSTOMERS
CREATE TABLE CUSTOMERS(
CUSTOMER_ID INT PRIMARY KEY AUTO_INCREMENT,
CUSTOMER_NAME VARCHAR(20) NOT NULL,
PHONE VARCHAR(15) UNIQUE,
EMAIL VARCHAR(50) UNIQUE
);

-- TABLE 3: ORDERS
CREATE TABLE ORDERS (
ORDER_ID INT PRIMARY KEY AUTO_INCREMENT,
CUSTOMER_ID INT,
ORDER_DATE DATETIME DEFAULT CURRENT_TIMESTAMP,
TOTAL_AMOUNT DECIMAL(10,2) DEFAULT 0,
ORDER_STATUS VARCHAR(30) DEFAULT "PENDING",
FOREIGN KEY (CUSTOMER_ID) REFERENCES CUSTOMERS(CUSTOMER_ID)
);

-- TABLE 4: ORDER_ITEMS
CREATE TABLE ORDER_ITEMS(
ORDER_ITEM_ID INT PRIMARY KEY AUTO_INCREMENT,
ORDER_ID INT NOT NULL,
MENU_ID INT NOT NULL,
QUANTITY INT NOT NULL,
ITEM_PRICE DECIMAL (10,2) NOT NULL,
FOREIGN KEY (ORDER_ID) REFERENCES ORDERS(ORDER_ID),
FOREIGN KEY (MENU_ID) REFERENCES MENU(SLNO)
);

-- SAMPLE DATA
INSERT INTO MENU (item_name, category, price, availability)
VALUES
('Chicken Biriyani', 'Main Course', 150, TRUE),
('Veg Biriyani', 'Main Course', 120, TRUE),
('Beef Biriyani', 'Main Course', 180, TRUE),
('Chicken Fried Rice', 'Main Course', 140, TRUE),
('Paneer Butter Masala', 'Main Course', 160, TRUE),
('Masala Dosa', 'Breakfast', 60, TRUE),
('Idli', 'Breakfast', 40, TRUE),
('Porotta', 'Bread', 15, TRUE),
('Chicken Curry', 'Side Dish', 100, TRUE),
('Fresh Lime Juice', 'Beverages', 30, TRUE),
('Cold Coffee', 'Beverages', 80, TRUE),
('Chocolate Ice Cream', 'Dessert', 50, TRUE);

INSERT INTO CUSTOMERS (customer_name, phone, email)
VALUES
('Arjun Kumar', '9876543210', 'arjun@gmail.com'),
('Anjali Menon', '9876543211', 'anjali@gmail.com'),
('Rahul Das', '9876543212', 'rahul@gmail.com'),
('Meera Nair', '9876543213', 'meera@gmail.com'),
('Vishnu Raj', '9876543214', 'vishnu@gmail.com'),
('Akhil Thomas', '9876543215', 'akhil@gmail.com'),
('Sneha S', '9876543216', 'sneha@gmail.com'),
('Amal Joseph', '9876543217', 'amal@gmail.com');

INSERT INTO ORDERS
(customer_id, total_amount, order_status)
VALUES
(1, 300, 'Completed'),
(2, 120, 'Pending'),
(3, 280, 'Completed'),
(4, 150, 'Preparing'),
(5, 230, 'Completed'),
(1, 180, 'Pending'),
(6, 200, 'Completed'),
(7, 90, 'Cancelled');

INSERT INTO ORDER_ITEMS
(order_id, menu_id, quantity, item_price)
VALUES
(1, 1, 2, 150),
(2, 2, 1, 120),
(3, 3, 1, 180),
(3, 10, 2, 30),
(3, 8, 1, 15),
(4, 1, 1, 150),
(5, 4, 1, 140),
(5, 10, 3, 30),
(6, 3, 1, 180),
(7, 5, 1, 160),
(7, 10, 1, 30),
(8, 6, 1, 60),
(8, 11, 1, 30);
