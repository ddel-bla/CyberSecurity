-- Seed the MySQL target (run by the official image on first start).
CREATE DATABASE IF NOT EXISTS shop;
USE shop;

DROP TABLE IF EXISTS products;
CREATE TABLE products (
    id INT,
    name VARCHAR(64),
    price VARCHAR(16),
    description VARCHAR(255)
);
INSERT INTO products VALUES
    (1, 'Laptop',   '999.00', 'Fast and light'),
    (2, 'Keyboard', '49.90',  'Mechanical, clicky'),
    (3, 'Monitor',  '199.00', '27 inch, 4K');

DROP TABLE IF EXISTS users;
CREATE TABLE users (
    id INT,
    username VARCHAR(64),
    password VARCHAR(64),
    email VARCHAR(128)
);
INSERT INTO users VALUES
    (1, 'admin', 'S3cr3t_P4ss!', 'admin@shop.local'),
    (2, 'alice', 'alicepw',      'alice@shop.local'),
    (3, 'bob',   'bobpw',        'bob@shop.local');
