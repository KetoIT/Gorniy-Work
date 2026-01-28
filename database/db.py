import aiosqlite
from config import DATABASE_PATH


async def init_database():
    async with aiosqlite.connect(DATABASE_PATH) as db:
        await db.execute("PRAGMA journal_mode=WAL")
        await db.execute("PRAGMA synchronous=NORMAL")
        await db.execute("PRAGMA cache_size=10000")
        await db.execute("PRAGMA temp_store=MEMORY")
        
        await db.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                telegram_id INTEGER UNIQUE NOT NULL,
                role TEXT NOT NULL,
                nickname TEXT NOT NULL,
                rating REAL DEFAULT 0.0,
                total_orders INTEGER DEFAULT 0,
                completed_orders INTEGER DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                last_active TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                daily_bids_count INTEGER DEFAULT 0,
                daily_bids_date TEXT
            )
        """)
        
        await db.execute("""
            CREATE TABLE IF NOT EXISTS orders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                unique_id TEXT UNIQUE NOT NULL,
                customer_id INTEGER NOT NULL,
                executor_id INTEGER,
                status TEXT NOT NULL,
                works_count INTEGER NOT NULL,
                deadline_days INTEGER NOT NULL,
                comment TEXT,
                method_files TEXT,
                extras TEXT,
                estimated_price TEXT,
                executor_price INTEGER,
                price_comment TEXT,
                result_file_id TEXT,
                refusal_reason TEXT,
                deadline TIMESTAMP,
                completed_works INTEGER,
                completion_comment TEXT,
                completion_location TEXT,
                payment_details TEXT,
                cancellation_requested INTEGER,
                ready_for_review INTEGER DEFAULT 0,
                payment_status TEXT DEFAULT 'pending',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (customer_id) REFERENCES users (id),
                FOREIGN KEY (executor_id) REFERENCES users (id)
            )
        """)
        
        await db.execute("""
            CREATE TABLE IF NOT EXISTS reviews (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_id INTEGER NOT NULL,
                customer_id INTEGER NOT NULL,
                executor_id INTEGER NOT NULL,
                rating INTEGER NOT NULL,
                comment TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (order_id) REFERENCES orders (id),
                FOREIGN KEY (customer_id) REFERENCES users (id),
                FOREIGN KEY (executor_id) REFERENCES users (id)
            )
        """)

        # Таблица откликов исполнителей на заказы (биржа вместо "кто первый взял")
        await db.execute("""
            CREATE TABLE IF NOT EXISTS bids (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_id INTEGER NOT NULL,
                executor_id INTEGER NOT NULL,
                proposed_price INTEGER NOT NULL,
                deadline_str TEXT NOT NULL,
                comment TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                status TEXT DEFAULT 'pending',
                FOREIGN KEY (order_id) REFERENCES orders (id),
                FOREIGN KEY (executor_id) REFERENCES users (id)
            )
        """)

        # Таблица сообщений анонимного чата между заказчиком и исполнителем
        await db.execute("""
            CREATE TABLE IF NOT EXISTS chat_messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_id INTEGER NOT NULL,
                from_user_id INTEGER NOT NULL,
                to_user_id INTEGER NOT NULL,
                message_type TEXT NOT NULL,  -- text/photo/document
                content TEXT NOT NULL,       -- текст сообщения или file_id
                timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (order_id) REFERENCES orders (id),
                FOREIGN KEY (from_user_id) REFERENCES users (id),
                FOREIGN KEY (to_user_id) REFERENCES users (id)
            )
        """)
        
        await db.execute("CREATE INDEX IF NOT EXISTS idx_orders_status ON orders(status)")
        await db.execute("CREATE INDEX IF NOT EXISTS idx_orders_customer ON orders(customer_id)")
        await db.execute("CREATE INDEX IF NOT EXISTS idx_orders_executor ON orders(executor_id)")
        await db.execute("CREATE INDEX IF NOT EXISTS idx_users_telegram ON users(telegram_id)")
        await db.execute("CREATE INDEX IF NOT EXISTS idx_bids_order ON bids(order_id)")
        await db.execute("CREATE INDEX IF NOT EXISTS idx_bids_executor ON bids(executor_id)")
        await db.execute("CREATE INDEX IF NOT EXISTS idx_chat_order ON chat_messages(order_id)")
        
        try:
            await db.execute("ALTER TABLE orders ADD COLUMN completed_works INTEGER")
        except:
            pass
        
        try:
            await db.execute("ALTER TABLE orders ADD COLUMN completion_comment TEXT")
        except:
            pass
        
        try:
            await db.execute("ALTER TABLE orders ADD COLUMN completion_location TEXT")
        except:
            pass
        
        try:
            await db.execute("ALTER TABLE orders ADD COLUMN payment_details TEXT")
        except:
            pass
        
        try:
            await db.execute("ALTER TABLE orders ADD COLUMN cancellation_requested INTEGER")
        except:
            pass
        
        try:
            await db.execute("ALTER TABLE orders ADD COLUMN ready_for_review INTEGER DEFAULT 0")
        except:
            pass
        
        try:
            await db.execute("ALTER TABLE orders ADD COLUMN estimated_price TEXT")
        except:
            pass

        # Новые поля для гибкой исходной цены заказа:
        # - original_price_range: строка с диапазоном, например "700-1200"
        # - original_price: точная цена, если заказчик указал одно число
        try:
            await db.execute("ALTER TABLE orders ADD COLUMN original_price_range TEXT")
        except:
            pass

        try:
            await db.execute("ALTER TABLE orders ADD COLUMN original_price INTEGER")
        except:
            pass

        # Статус платежа по заказу: pending / paid / refunded
        try:
            await db.execute("ALTER TABLE orders ADD COLUMN payment_status TEXT DEFAULT 'pending'")
        except:
            pass

        # Поле для хранения последней активности пользователя
        try:
            await db.execute("ALTER TABLE users ADD COLUMN last_active TIMESTAMP")
        except:
            pass

        # Поля для дневного лимита откликов исполнителя
        try:
            await db.execute("ALTER TABLE users ADD COLUMN daily_bids_count INTEGER DEFAULT 0")
        except:
            pass

        try:
            await db.execute("ALTER TABLE users ADD COLUMN daily_bids_date TEXT")
        except:
            pass

        # ---------------- Paritypay invoice fields ----------------
        # Храним id инвойса, ссылку, последний статус и сумму инвойса.
        try:
            await db.execute("ALTER TABLE orders ADD COLUMN paritypay_invoice_id TEXT")
        except:
            pass

        try:
            await db.execute("ALTER TABLE orders ADD COLUMN paritypay_invoice_url TEXT")
        except:
            pass

        try:
            await db.execute("ALTER TABLE orders ADD COLUMN paritypay_invoice_status TEXT")
        except:
            pass

        try:
            await db.execute("ALTER TABLE orders ADD COLUMN paritypay_invoice_amount INTEGER")
        except:
            pass

        # ---------------- Executor card number ----------------
        try:
            await db.execute("ALTER TABLE users ADD COLUMN card_number TEXT")
        except:
            pass

        # ---------------- Payment method and bank ----------------
        try:
            await db.execute("ALTER TABLE users ADD COLUMN payment_method TEXT")
        except:
            pass

        try:
            await db.execute("ALTER TABLE users ADD COLUMN bank_name TEXT")
        except:
            pass
        
        await db.commit()
