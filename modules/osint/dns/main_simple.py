#!/usr/bin/env python3
"""
Module DNS OSINT - Version simplifiée pour tests Docker
"""

import asyncio
import logging
import socket
import redis.asyncio as aioredis
from typing import Dict, List

# Configuration des logs
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)


class SimpleDNSModule:
    """Module DNS OSINT simplifié pour environnement Docker"""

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

    def socket_dns_lookup(self, hostname: str) -> Dict:
        """Lookup DNS avec socket (compatible Docker)"""
        try:
            ip_list = socket.gethostbyname_ex(hostname)
            return {
                "hostname": hostname,
                "canonical_name": ip_list[0],
                "aliases": ip_list[1],
                "ip_addresses": ip_list[2],
                "status": "success"
            }
        except Exception as e:
            return {
                "hostname": hostname,
                "error": str(e),
                "status": "error"
            }

    def reverse_socket_lookup(self, ip: str) -> Dict:
        """Reverse lookup avec socket"""
        try:
            hostname = socket.gethostbyaddr(ip)
            return {
                "ip": ip,
                "hostname": hostname[0],
                "aliases": hostname[1],
                "status": "success"
            }
        except Exception as e:
            return {
                "ip": ip,
                "error": str(e),
                "status": "error"
            }

    async def test_dns_operations(self):
        """Tests DNS avec les services Docker internes"""
        logger.info("🔍 Démarrage des tests DNS Docker...")

        # Test des services Docker internes
        test_hosts = [
            "postgres",       # Service PostgreSQL
            "redis",          # Service Redis
            "api-gateway-simple"  # Notre API Gateway
        ]

        results = []

        for hostname in test_hosts:
            logger.info(f"🌐 Test DNS pour {hostname}")

            # Test DNS lookup
            dns_result = self.socket_dns_lookup(hostname)
            results.append(dns_result)

            if dns_result["status"] == "success":
                logger.info(f"✅ DNS lookup pour {hostname}: {dns_result['ip_addresses']}")

                # Test reverse lookup sur la première IP
                if dns_result["ip_addresses"]:
                    first_ip = dns_result["ip_addresses"][0]
                    reverse_result = self.reverse_socket_lookup(first_ip)
                    results.append(reverse_result)

                    if reverse_result["status"] == "success":
                        logger.info(f"✅ Reverse DNS pour {first_ip}: {reverse_result['hostname']}")
                    else:
                        logger.warning(f"⚠️  Reverse DNS failed pour {first_ip}: {reverse_result['error']}")
            else:
                logger.error(f"❌ DNS lookup failed pour {hostname}: {dns_result['error']}")

        # Test de connectivité réseau
        await self.test_network_connectivity()

        # Sauvegarder les résultats dans Redis si connecté
        if self.redis_client:
            try:
                cache_key = f"dns:docker:results:{int(asyncio.get_event_loop().time())}"
                await self.redis_client.setex(cache_key, 3600, str(results))
                logger.info(f"✅ Résultats sauvegardés dans Redis: {cache_key}")
            except Exception as e:
                logger.error(f"❌ Erreur sauvegarde Redis: {e}")

        return results

    async def test_network_connectivity(self):
        """Test de connectivité réseau entre conteneurs"""
        logger.info("🔗 Test de connectivité réseau...")

        services_to_test = [
            ("postgres", 5432),
            ("redis", 6379),
            ("osint-api-gateway-simple", 8080)
        ]

        for service, port in services_to_test:
            try:
                # Test de connexion TCP
                reader, writer = await asyncio.wait_for(
                    asyncio.open_connection(service, port),
                    timeout=5.0
                )
                writer.close()
                await writer.wait_closed()
                logger.info(f"✅ Connectivité {service}:{port} OK")
            except Exception as e:
                logger.warning(f"⚠️  Connectivité {service}:{port} failed: {e}")

    async def run(self):
        """Point d'entrée principal"""
        logger.info("🚀 Démarrage du module DNS OSINT simplifié")

        # Connexion Redis
        await self.connect_redis()

        # Tests DNS
        results = await self.test_dns_operations()

        # Affichage du résumé
        successful_tests = sum(1 for r in results if r.get("status") == "success")
        total_tests = len(results)

        logger.info(f"📊 Résumé: {successful_tests}/{total_tests} tests DNS réussis")

        if successful_tests > 0:
            logger.info("🎉 Module DNS OSINT simplifié fonctionnel !")
        else:
            logger.warning("⚠️  Peu de tests DNS réussis (normal en environnement Docker isolé)")

        # Maintenir le conteneur actif
        logger.info("📡 Module DNS en écoute...")
        while True:
            await asyncio.sleep(60)


async def main():
    """Fonction principale"""
    module = SimpleDNSModule()
    await module.run()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("⚠️  Module DNS arrêté par l'utilisateur")
    except Exception as e:
        logger.error(f"❌ Erreur fatale: {e}")
        exit(1)