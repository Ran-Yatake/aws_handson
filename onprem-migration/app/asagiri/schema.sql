-- あさぎり木工 注文台帳（古いサーバーの MariaDB で、長年使われてきた形）
CREATE TABLE customers (
  id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
  code VARCHAR(20) NOT NULL,
  name VARCHAR(100) NOT NULL,
  area VARCHAR(40) NOT NULL,
  UNIQUE KEY uq_customers_code (code)
) ENGINE=InnoDB;

CREATE TABLE products (
  id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
  code VARCHAR(20) NOT NULL,
  name VARCHAR(100) NOT NULL,
  price INT NOT NULL,
  UNIQUE KEY uq_products_code (code)
) ENGINE=InnoDB;

CREATE TABLE orders (
  id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
  order_no VARCHAR(30) NOT NULL,
  customer_id INT NOT NULL,
  status VARCHAR(20) NOT NULL,
  memo VARCHAR(500) NOT NULL DEFAULT '',
  created_at DATETIME NOT NULL,
  updated_at DATETIME NOT NULL,
  UNIQUE KEY uq_orders_no (order_no),
  KEY ix_orders_created (created_at),
  CONSTRAINT fk_orders_customer FOREIGN KEY (customer_id) REFERENCES customers (id)
) ENGINE=InnoDB;

-- 注文を消すと、明細も「データベースが自動で」消す（ON DELETE CASCADE）。06 章で大事になる
CREATE TABLE order_items (
  id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
  order_id INT NOT NULL,
  product_id INT NOT NULL,
  quantity INT NOT NULL,
  unit_price INT NOT NULL,
  KEY ix_items_order (order_id),
  CONSTRAINT fk_items_order FOREIGN KEY (order_id) REFERENCES orders (id) ON DELETE CASCADE,
  CONSTRAINT fk_items_product FOREIGN KEY (product_id) REFERENCES products (id)
) ENGINE=InnoDB;

CREATE TABLE attachments (
  id INT NOT NULL AUTO_INCREMENT PRIMARY KEY,
  order_id INT NOT NULL,
  stored_name VARCHAR(80) NOT NULL,
  original_name VARCHAR(200) NOT NULL,
  size INT NOT NULL,
  created_at DATETIME NOT NULL,
  KEY ix_attachments_order (order_id),
  CONSTRAINT fk_attachments_order FOREIGN KEY (order_id) REFERENCES orders (id) ON DELETE CASCADE
) ENGINE=InnoDB;

-- 夜のバッチが書く表
CREATE TABLE daily_summary (
  summary_date DATE NOT NULL PRIMARY KEY,
  order_count INT NOT NULL,
  amount BIGINT NOT NULL,
  created_at DATETIME NOT NULL
) ENGINE=InnoDB;

-- 主キーがない表（07 章で、DMS の検証が使えない例になる）
CREATE TABLE access_log (
  logged_at DATETIME NOT NULL,
  path VARCHAR(200) NOT NULL,
  status INT NOT NULL,
  KEY ix_access_time (logged_at)
) ENGINE=InnoDB;

-- だれも使っていない、昔の控え
CREATE TABLE orders_2019_bak (
  id INT NOT NULL PRIMARY KEY,
  order_no VARCHAR(30) NOT NULL,
  memo VARCHAR(500) NOT NULL
) ENGINE=InnoDB;
