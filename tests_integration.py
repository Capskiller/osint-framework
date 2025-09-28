#!/usr/bin/env python3
"""
Tests d'intégration complets pour le Framework OSINT
"""

import asyncio
import json
import time
from typing import Dict, List, Optional
import aiohttp
import asyncpg
import redis.asyncio as aioredis


class OSINTFrameworkTester:
    """Testeur complet du framework OSINT"""

    def __init__(self, base_url: str = "http://localhost:8080"):
        self.base_url = base_url
        self.session = None
        self.results = []

    async def __aenter__(self):
        self.session = aiohttp.ClientSession()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if self.session:
            await self.session.close()

    def log_result(self, test_name: str, success: bool, details: str = "", duration: float = 0):
        """Enregistrer le résultat d'un test"""
        status = "✅ PASS" if success else "❌ FAIL"
        duration_str = f"({duration:.3f}s)" if duration > 0 else ""

        result = {
            "test": test_name,
            "success": success,
            "details": details,
            "duration": duration
        }
        self.results.append(result)

        print(f"{status} {test_name} {duration_str}")
        if details and not success:
            print(f"     💬 {details}")

    async def test_api_connectivity(self):
        """Test 1: Connectivité de base de l'API"""
        start_time = time.time()
        try:
            async with self.session.get(f"{self.base_url}/") as response:
                if response.status == 200:
                    data = await response.json()
                    duration = time.time() - start_time
                    self.log_result("API Connectivity", True, f"Version: {data.get('version')}", duration)
                    return True
                else:
                    duration = time.time() - start_time
                    self.log_result("API Connectivity", False, f"Status: {response.status}", duration)
                    return False
        except Exception as e:
            duration = time.time() - start_time
            self.log_result("API Connectivity", False, str(e), duration)
            return False

    async def test_health_endpoint(self):
        """Test 2: Endpoint de santé détaillé"""
        start_time = time.time()
        try:
            async with self.session.get(f"{self.base_url}/health") as response:
                if response.status == 200:
                    data = await response.json()
                    duration = time.time() - start_time

                    # Vérifier les services
                    services_status = data.get("services", {})
                    redis_healthy = services_status.get("redis") == "healthy"
                    postgres_healthy = services_status.get("postgres") == "healthy"

                    overall_healthy = redis_healthy and postgres_healthy
                    details = f"Redis: {services_status.get('redis')}, PostgreSQL: {services_status.get('postgres')}"

                    self.log_result("Health Check", overall_healthy, details, duration)
                    return overall_healthy
                else:
                    duration = time.time() - start_time
                    self.log_result("Health Check", False, f"Status: {response.status}", duration)
                    return False
        except Exception as e:
            duration = time.time() - start_time
            self.log_result("Health Check", False, str(e), duration)
            return False

    async def test_config_endpoint(self):
        """Test 3: Endpoint de configuration"""
        start_time = time.time()
        try:
            async with self.session.get(f"{self.base_url}/config") as response:
                if response.status == 200:
                    data = await response.json()
                    duration = time.time() - start_time

                    # Vérifier que les champs essentiels sont présents
                    required_fields = ["environment", "postgres_host", "redis_host", "has_secret_key"]
                    missing_fields = [field for field in required_fields if field not in data]

                    if not missing_fields:
                        env = data.get("environment")
                        self.log_result("Config Endpoint", True, f"Environment: {env}", duration)
                        return True
                    else:
                        self.log_result("Config Endpoint", False, f"Missing fields: {missing_fields}", duration)
                        return False
                else:
                    duration = time.time() - start_time
                    self.log_result("Config Endpoint", False, f"Status: {response.status}", duration)
                    return False
        except Exception as e:
            duration = time.time() - start_time
            self.log_result("Config Endpoint", False, str(e), duration)
            return False

    async def test_redis_operations(self):
        """Test 4: Opérations Redis via API"""
        start_time = time.time()
        try:
            async with self.session.post(f"{self.base_url}/test/redis") as response:
                if response.status == 200:
                    data = await response.json()
                    duration = time.time() - start_time

                    # Vérifier que l'écriture/lecture fonctionne
                    success = data.get("status") == "success" and data.get("match") is True
                    details = f"Write/Read match: {data.get('match')}"

                    self.log_result("Redis Operations", success, details, duration)
                    return success
                else:
                    duration = time.time() - start_time
                    text = await response.text()
                    self.log_result("Redis Operations", False, f"Status: {response.status}, {text}", duration)
                    return False
        except Exception as e:
            duration = time.time() - start_time
            self.log_result("Redis Operations", False, str(e), duration)
            return False

    async def test_postgres_operations(self):
        """Test 5: Opérations PostgreSQL via API"""
        start_time = time.time()
        try:
            async with self.session.post(f"{self.base_url}/test/postgres") as response:
                if response.status == 200:
                    data = await response.json()
                    duration = time.time() - start_time

                    # Vérifier que l'insertion/lecture fonctionne
                    success = data.get("status") == "success" and data.get("inserted_id") is not None
                    details = f"Inserted ID: {data.get('inserted_id')}"

                    self.log_result("PostgreSQL Operations", success, details, duration)
                    return success
                else:
                    duration = time.time() - start_time
                    text = await response.text()
                    self.log_result("PostgreSQL Operations", False, f"Status: {response.status}, {text}", duration)
                    return False
        except Exception as e:
            duration = time.time() - start_time
            self.log_result("PostgreSQL Operations", False, str(e), duration)
            return False

    async def test_concurrent_requests(self, num_requests: int = 10):
        """Test 6: Requêtes concurrentes"""
        start_time = time.time()

        async def make_request():
            try:
                async with self.session.get(f"{self.base_url}/health") as response:
                    return response.status == 200
            except:
                return False

        try:
            # Lancer plusieurs requêtes en parallèle
            tasks = [make_request() for _ in range(num_requests)]
            results = await asyncio.gather(*tasks)

            duration = time.time() - start_time
            successful_requests = sum(results)
            success_rate = successful_requests / num_requests

            success = success_rate >= 0.9  # Au moins 90% de succès
            details = f"{successful_requests}/{num_requests} successful ({success_rate:.1%})"

            self.log_result("Concurrent Requests", success, details, duration)
            return success
        except Exception as e:
            duration = time.time() - start_time
            self.log_result("Concurrent Requests", False, str(e), duration)
            return False

    async def test_error_handling(self):
        """Test 7: Gestion d'erreurs"""
        start_time = time.time()
        try:
            # Test d'un endpoint inexistant
            async with self.session.get(f"{self.base_url}/nonexistent") as response:
                duration = time.time() - start_time

                # Doit retourner 404
                success = response.status == 404
                details = f"404 for nonexistent endpoint: {success}"

                self.log_result("Error Handling", success, details, duration)
                return success
        except Exception as e:
            duration = time.time() - start_time
            self.log_result("Error Handling", False, str(e), duration)
            return False

    async def test_response_times(self):
        """Test 8: Temps de réponse"""
        response_times = []

        for i in range(5):
            start_time = time.time()
            try:
                async with self.session.get(f"{self.base_url}/health") as response:
                    if response.status == 200:
                        response_times.append(time.time() - start_time)
            except:
                pass

            await asyncio.sleep(0.1)  # Petite pause entre les requêtes

        if response_times:
            avg_time = sum(response_times) / len(response_times)
            max_time = max(response_times)

            # Critères: moyenne < 0.5s, max < 1s
            success = avg_time < 0.5 and max_time < 1.0
            details = f"Avg: {avg_time:.3f}s, Max: {max_time:.3f}s"

            self.log_result("Response Times", success, details, avg_time)
            return success
        else:
            self.log_result("Response Times", False, "No successful requests")
            return False

    async def run_all_tests(self):
        """Exécuter tous les tests"""
        print("🧪 TESTS D'INTÉGRATION COMPLETS - Framework OSINT")
        print("=" * 60)

        tests = [
            self.test_api_connectivity,
            self.test_health_endpoint,
            self.test_config_endpoint,
            self.test_redis_operations,
            self.test_postgres_operations,
            self.test_concurrent_requests,
            self.test_error_handling,
            self.test_response_times,
        ]

        passed = 0
        total = len(tests)

        for test in tests:
            try:
                if await test():
                    passed += 1
            except Exception as e:
                print(f"❌ {test.__name__} - Exception: {e}")

            await asyncio.sleep(0.1)  # Petite pause entre les tests

        print("\n" + "=" * 60)
        print(f"📊 RÉSULTATS: {passed}/{total} tests réussis ({passed/total:.1%})")

        if passed == total:
            print("🎉 TOUS LES TESTS SONT PASSÉS ! L'application fonctionne parfaitement.")
        elif passed >= total * 0.8:
            print("✅ La plupart des tests sont passés. Quelques points à améliorer.")
        else:
            print("⚠️  Plusieurs tests ont échoué. Des corrections sont nécessaires.")

        return passed, total

    def print_detailed_results(self):
        """Afficher les résultats détaillés"""
        print("\n📋 DÉTAILS DES TESTS:")
        print("-" * 40)

        for i, result in enumerate(self.results, 1):
            status = "✅" if result["success"] else "❌"
            print(f"{i:2}. {status} {result['test']}")
            if result["details"]:
                print(f"      💬 {result['details']}")
            if result["duration"] > 0:
                print(f"      ⏱️  {result['duration']:.3f}s")
            print()


async def main():
    """Fonction principale"""
    print("⏳ Démarrage des tests d'intégration...")
    print("🔗 URL de test: http://localhost:8080")
    print()

    async with OSINTFrameworkTester() as tester:
        passed, total = await tester.run_all_tests()
        tester.print_detailed_results()

        return 0 if passed == total else 1


if __name__ == "__main__":
    try:
        exit_code = asyncio.run(main())
        exit(exit_code)
    except KeyboardInterrupt:
        print("\n⚠️  Tests interrompus par l'utilisateur")
        exit(1)
    except Exception as e:
        print(f"\n❌ Erreur fatale: {e}")
        exit(1)