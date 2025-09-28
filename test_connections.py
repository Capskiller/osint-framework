#!/usr/bin/env python3
"""Test des connexions aux bases de données PostgreSQL et Redis"""

import asyncio
import sys
from pathlib import Path

# Ajouter le répertoire racine au PYTHONPATH
sys.path.insert(0, str(Path(__file__).parent))

import asyncpg
import redis
from core.config.settings import get_settings

async def test_postgres_connection():
    """Test de connexion PostgreSQL"""
    settings = get_settings()

    try:
        # Test de connexion avec asyncpg
        conn = await asyncpg.connect(settings.database.url.replace("+asyncpg", ""))

        # Test d'une requête simple
        result = await conn.fetchval("SELECT version()")
        print(f"✅ PostgreSQL connecté: {result}")

        # Test de création d'une table simple
        await conn.execute("""
            CREATE TABLE IF NOT EXISTS test_table (
                id SERIAL PRIMARY KEY,
                name VARCHAR(50)
            )
        """)

        # Test d'insertion et lecture
        await conn.execute("INSERT INTO test_table (name) VALUES ($1)", "test")
        count = await conn.fetchval("SELECT COUNT(*) FROM test_table")
        print(f"✅ PostgreSQL tests: {count} enregistrement(s) trouvé(s)")

        # Nettoyage
        await conn.execute("DROP TABLE test_table")
        await conn.close()

        return True

    except Exception as e:
        print(f"❌ Erreur PostgreSQL: {e}")
        return False

def test_redis_connection():
    """Test de connexion Redis"""
    settings = get_settings()

    try:
        # Test de connexion Redis
        r = redis.from_url(settings.redis.url, decode_responses=True)

        # Test ping
        pong = r.ping()
        print(f"✅ Redis connecté: ping -> {pong}")

        # Test set/get
        r.set("test_key", "test_value", ex=60)
        value = r.get("test_key")
        print(f"✅ Redis tests: test_key -> {value}")

        # Test des structures de données
        r.lpush("test_list", "item1", "item2")
        list_length = r.llen("test_list")
        print(f"✅ Redis liste: {list_length} éléments")

        # Nettoyage
        r.delete("test_key", "test_list")

        return True

    except Exception as e:
        print(f"❌ Erreur Redis: {e}")
        return False

async def main():
    """Test principal"""
    print("🔍 Test des connexions aux bases de données...\n")

    # Test PostgreSQL
    print("📊 Test PostgreSQL:")
    postgres_ok = await test_postgres_connection()

    print("\n📦 Test Redis:")
    redis_ok = test_redis_connection()

    print("\n" + "="*50)
    if postgres_ok and redis_ok:
        print("✅ Tous les tests de connexion ont réussi !")
        return 0
    else:
        print("❌ Certains tests ont échoué")
        return 1

if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)