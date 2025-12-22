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
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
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
        
        await db.execute("CREATE INDEX IF NOT EXISTS idx_orders_status ON orders(status)")
        await db.execute("CREATE INDEX IF NOT EXISTS idx_orders_customer ON orders(customer_id)")
        await db.execute("CREATE INDEX IF NOT EXISTS idx_orders_executor ON orders(executor_id)")
        await db.execute("CREATE INDEX IF NOT EXISTS idx_users_telegram ON users(telegram_id)")
        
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
        
        await db.commit()
