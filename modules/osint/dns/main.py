#!/usr/bin/env python3
"""
Module DNS OSINT - Tests de base
"""

import asyncio
import logging
import socket
import dns.resolver
import dns.reversename
import redis.asyncio as aioredis
from typing import Dict, List, Optional

# Configuration des logs
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)


class DNSModule:
    """Module DNS OSINT pour tests de base"""

    def __init__(self, redis_url: str = "redis://:test-redis-password@redis:6379/0"):
        self.redis_url = redis_url
        self.redis_client = None

    async def connect_redis(self):
        """Connexion à Redis"""
        try:
            self.redis_client = aioredis.from_url(self.redis_url, decode_responses=True)
            await self.redis_client.ping()
            logger.info("✅ Redis connecté")
            return True
        except Exception as e:
            logger.error(f"❌ Erreur Redis: {e}")
            return False

    def dns_lookup(self, domain: str, record_type: str = 'A') -> Dict:
        """Lookup DNS basique"""
        try:
            resolver = dns.resolver.Resolver()
            # Utiliser des serveurs DNS publics
            resolver.nameservers = ['8.8.8.8', '1.1.1.1']
            answers = resolver.resolve(domain, record_type)

            results = []
            for answer in answers:
                results.append(str(answer))

            return {
                "domain": domain,
                "type": record_type,
                "results": results,
                "status": "success"
            }
        except Exception as e:
            return {
                "domain": domain,
                "type": record_type,
                "error": str(e),
                "status": "error"
            }

    def reverse_dns_lookup(self, ip: str) -> Dict:
        """Reverse DNS lookup"""
        try:
            resolver = dns.resolver.Resolver()
            resolver.nameservers = ['8.8.8.8', '1.1.1.1']
            reverse_name = dns.reversename.from_address(ip)
            answers = resolver.resolve(reverse_name, 'PTR')

            results = []
            for answer in answers:
                results.append(str(answer))

            return {
                "ip": ip,
                "hostnames": results,
                "status": "success"
            }
        except Exception as e:
            return {
                "ip": ip,
                "error": str(e),
                "status": "error"
            }

    async def test_dns_operations(self):
        """Tests DNS de base"""
        logger.info("🔍 Démarrage des tests DNS...")

        # Test domaines connus
        test_domains = [
            "google.com",
            "github.com",
            "example.com"
        ]

        results = []

        for domain in test_domains:
            logger.info(f"🌐 Test DNS pour {domain}")

            # Test A record
            a_result = self.dns_lookup(domain, 'A')
            results.append(a_result)

            if a_result["status"] == "success":
                logger.info(f"✅ A records pour {domain}: {a_result['results']}")

                # Test reverse DNS sur la première IP
                if a_result["results"]:
                    first_ip = a_result["results"][0]
                    reverse_result = self.reverse_dns_lookup(first_ip)
                    results.append(reverse_result)

                    if reverse_result["status"] == "success":
                        logger.info(f"✅ Reverse DNS pour {first_ip}: {reverse_result['hostnames']}")
                    else:
                        logger.warning(f"⚠️  Reverse DNS failed pour {first_ip}: {reverse_result['error']}")
            else:
                logger.error(f"❌ DNS lookup failed pour {domain}: {a_result['error']}")

            # Test MX record
            mx_result = self.dns_lookup(domain, 'MX')
            results.append(mx_result)

            if mx_result["status"] == "success":
                logger.info(f"✅ MX records pour {domain}: {mx_result['results']}")

        # Sauvegarder les résultats dans Redis si connecté
        if self.redis_client:
            try:
                cache_key = f"dns:test:results:{int(asyncio.get_event_loop().time())}"
                await self.redis_client.setex(cache_key, 3600, str(results))
                logger.info(f"✅ Résultats sauvegardés dans Redis: {cache_key}")
            except Exception as e:
                logger.error(f"❌ Erreur sauvegarde Redis: {e}")

        return results

    async def run(self):
        """Point d'entrée principal"""
        logger.info("🚀 Démarrage du module DNS OSINT")

        # Connexion Redis
        await self.connect_redis()

        # Tests DNS
        results = await self.test_dns_operations()

        # Affichage du résumé
        successful_tests = sum(1 for r in results if r.get("status") == "success")
        total_tests = len(results)

        logger.info(f"📊 Résumé: {successful_tests}/{total_tests} tests DNS réussis")

        if successful_tests > 0:
            logger.info("🎉 Module DNS OSINT fonctionnel !")
        else:
            logger.error("❌ Aucun test DNS réussi")

        # Maintenir le conteneur actif
        logger.info("📡 Module DNS en écoute...")
        while True:
            await asyncio.sleep(60)  # Check toutes les minutes


async def main():
    """Fonction principale"""
    module = DNSModule()
    await module.run()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("⚠️  Module DNS arrêté par l'utilisateur")
    except Exception as e:
        logger.error(f"❌ Erreur fatale: {e}")
        exit(1)