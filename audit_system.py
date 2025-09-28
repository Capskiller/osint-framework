#!/usr/bin/env python3
"""
Auditeur complet du Framework OSINT
"""

import asyncio
import json
import time
from typing import Dict, List, Any
import aiohttp
import subprocess
import os
from datetime import datetime

class OSINTSystemAuditor:
    """Auditeur complet du système OSINT"""

    def __init__(self):
        self.results = {
            "timestamp": datetime.now().isoformat(),
            "infrastructure": {},
            "services": {},
            "apis": {},
            "connectivity": {},
            "performance": {},
            "security": {},
            "recommendations": []
        }

    def audit_docker_containers(self):
        """Audit des conteneurs Docker"""
        try:
            # Conteneurs actifs
            result = subprocess.run(['docker', 'ps', '--format', '{{.Names}}\t{{.Status}}\t{{.Ports}}'],
                                  capture_output=True, text=True)

            containers = []
            if result.returncode == 0:
                for line in result.stdout.strip().split('\n'):
                    if line and 'osint' in line:
                        parts = line.split('\t')
                        containers.append({
                            "name": parts[0],
                            "status": parts[1] if len(parts) > 1 else "unknown",
                            "ports": parts[2] if len(parts) > 2 else "none"
                        })

            self.results["infrastructure"]["containers"] = containers
            return containers
        except Exception as e:
            self.results["infrastructure"]["containers_error"] = str(e)
            return []

    def audit_docker_networks(self):
        """Audit des réseaux Docker"""
        try:
            result = subprocess.run(['docker', 'network', 'ls'], capture_output=True, text=True)
            networks = []

            if result.returncode == 0:
                lines = result.stdout.strip().split('\n')[1:]  # Skip header
                for line in lines:
                    if 'osint' in line:
                        parts = line.split()
                        networks.append({
                            "id": parts[0],
                            "name": parts[1],
                            "driver": parts[2],
                            "scope": parts[3] if len(parts) > 3 else "unknown"
                        })

            self.results["infrastructure"]["networks"] = networks
            return networks
        except Exception as e:
            self.results["infrastructure"]["networks_error"] = str(e)
            return []

    def audit_docker_volumes(self):
        """Audit des volumes Docker"""
        try:
            result = subprocess.run(['docker', 'volume', 'ls'], capture_output=True, text=True)
            volumes = []

            if result.returncode == 0:
                lines = result.stdout.strip().split('\n')[1:]  # Skip header
                for line in lines:
                    if 'osint' in line or 'postgres' in line or 'redis' in line:
                        parts = line.split()
                        volumes.append({
                            "driver": parts[0],
                            "name": parts[1]
                        })

            self.results["infrastructure"]["volumes"] = volumes
            return volumes
        except Exception as e:
            self.results["infrastructure"]["volumes_error"] = str(e)
            return []

    async def audit_api_endpoints(self):
        """Audit des endpoints API"""
        base_url = "http://localhost:8080"
        endpoints = [
            {"path": "/", "method": "GET", "name": "Root"},
            {"path": "/health", "method": "GET", "name": "Health Check"},
            {"path": "/config", "method": "GET", "name": "Configuration"},
            {"path": "/test/redis", "method": "POST", "name": "Redis Test"},
            {"path": "/test/postgres", "method": "POST", "name": "PostgreSQL Test"}
        ]

        api_results = []

        async with aiohttp.ClientSession() as session:
            for endpoint in endpoints:
                start_time = time.time()
                try:
                    if endpoint["method"] == "GET":
                        async with session.get(f"{base_url}{endpoint['path']}") as response:
                            status = response.status
                            content = await response.text()
                    else:  # POST
                        async with session.post(f"{base_url}{endpoint['path']}") as response:
                            status = response.status
                            content = await response.text()

                    duration = time.time() - start_time

                    api_results.append({
                        "name": endpoint["name"],
                        "path": endpoint["path"],
                        "method": endpoint["method"],
                        "status": status,
                        "success": 200 <= status < 300,
                        "response_time": round(duration * 1000, 2),
                        "content_length": len(content)
                    })

                except Exception as e:
                    duration = time.time() - start_time
                    api_results.append({
                        "name": endpoint["name"],
                        "path": endpoint["path"],
                        "method": endpoint["method"],
                        "status": 0,
                        "success": False,
                        "response_time": round(duration * 1000, 2),
                        "error": str(e)
                    })

        self.results["apis"]["endpoints"] = api_results
        return api_results

    async def audit_mcp_server(self):
        """Audit du serveur MCP"""
        try:
            # Test de connectivité MCP sur port 8081
            reader, writer = await asyncio.wait_for(
                asyncio.open_connection('localhost', 8081),
                timeout=5.0
            )
            writer.close()
            await writer.wait_closed()

            self.results["services"]["mcp"] = {
                "status": "reachable",
                "port": 8081,
                "connectivity": True
            }
            return True
        except Exception as e:
            self.results["services"]["mcp"] = {
                "status": "unreachable",
                "port": 8081,
                "connectivity": False,
                "error": str(e)
            }
            return False

    def audit_file_structure(self):
        """Audit de la structure des fichiers"""
        important_files = [
            "docker-compose.yml",
            ".env",
            "pyproject.toml",
            "core/config/settings.py",
            "services/gateway/main_simple.py",
            "modules/mcp/server_simple.py",
            "modules/osint/dns/main_simple.py"
        ]

        structure = {}
        for file_path in important_files:
            full_path = f"/Users/caps/Documents/ai_coding/cps_sonnar/{file_path}"
            structure[file_path] = {
                "exists": os.path.exists(full_path),
                "size": os.path.getsize(full_path) if os.path.exists(full_path) else 0,
                "readable": os.access(full_path, os.R_OK) if os.path.exists(full_path) else False
            }

        self.results["infrastructure"]["file_structure"] = structure
        return structure

    async def audit_performance(self):
        """Audit des performances"""
        base_url = "http://localhost:8080"

        # Test de charge simple
        concurrent_requests = 5
        start_time = time.time()

        async def make_request():
            async with aiohttp.ClientSession() as session:
                try:
                    async with session.get(f"{base_url}/health") as response:
                        return response.status == 200
                except:
                    return False

        tasks = [make_request() for _ in range(concurrent_requests)]
        results = await asyncio.gather(*tasks)

        total_time = time.time() - start_time
        success_rate = sum(results) / len(results)

        self.results["performance"] = {
            "concurrent_requests": concurrent_requests,
            "total_time": round(total_time, 3),
            "success_rate": round(success_rate, 2),
            "requests_per_second": round(concurrent_requests / total_time, 2)
        }

    def generate_recommendations(self):
        """Générer des recommandations"""
        recommendations = []

        # Vérifier les conteneurs
        containers = self.results["infrastructure"].get("containers", [])
        expected_containers = ["osint-api-gateway-simple", "osint-mcp-server-simple", "osint-dns-simple", "osint-postgres", "osint-redis"]

        running_containers = [c["name"] for c in containers]
        missing_containers = [name for name in expected_containers if name not in running_containers]

        if missing_containers:
            recommendations.append({
                "type": "critical",
                "category": "infrastructure",
                "title": "Conteneurs manquants",
                "description": f"Les conteneurs suivants ne sont pas en cours d'exécution: {', '.join(missing_containers)}",
                "action": "Exécuter 'docker-compose up -d' pour démarrer tous les services"
            })

        # Vérifier les APIs
        api_endpoints = self.results["apis"].get("endpoints", [])
        failed_apis = [ep for ep in api_endpoints if not ep.get("success", False)]

        if failed_apis:
            recommendations.append({
                "type": "warning",
                "category": "api",
                "title": "Endpoints API défaillants",
                "description": f"{len(failed_apis)} endpoint(s) ne répondent pas correctement",
                "action": "Vérifier les logs des services et corriger les erreurs"
            })

        # Vérifier les performances
        perf = self.results.get("performance", {})
        if perf.get("success_rate", 0) < 0.9:
            recommendations.append({
                "type": "warning",
                "category": "performance",
                "title": "Performances dégradées",
                "description": f"Taux de succès: {perf.get('success_rate', 0)*100:.1f}%",
                "action": "Investiguer les causes de latence et optimiser"
            })

        # Interface utilisateur manquante
        recommendations.append({
            "type": "info",
            "category": "interface",
            "title": "Interface utilisateur manquante",
            "description": "Aucune interface graphique n'est actuellement disponible",
            "action": "Développer une interface web pour interagir avec le système"
        })

        # Documentation
        recommendations.append({
            "type": "info",
            "category": "documentation",
            "title": "Documentation incomplète",
            "description": "La documentation utilisateur n'est pas exhaustive",
            "action": "Créer une documentation complète avec guides et exemples"
        })

        self.results["recommendations"] = recommendations

    async def run_full_audit(self):
        """Exécuter l'audit complet"""
        print("🔍 AUDIT COMPLET DU FRAMEWORK OSINT")
        print("=" * 50)

        # Infrastructure
        print("📦 Audit de l'infrastructure Docker...")
        self.audit_docker_containers()
        self.audit_docker_networks()
        self.audit_docker_volumes()
        self.audit_file_structure()

        # Services
        print("🔧 Audit des services...")
        await self.audit_mcp_server()

        # APIs
        print("🌐 Audit des APIs...")
        await self.audit_api_endpoints()

        # Performance
        print("⚡ Audit des performances...")
        await self.audit_performance()

        # Recommandations
        print("💡 Génération des recommandations...")
        self.generate_recommendations()

        return self.results

    def print_summary(self):
        """Afficher un résumé de l'audit"""
        print("\n" + "=" * 50)
        print("📊 RÉSUMÉ DE L'AUDIT")
        print("=" * 50)

        # Infrastructure
        containers = self.results["infrastructure"].get("containers", [])
        print(f"📦 Conteneurs actifs: {len(containers)}")
        for container in containers:
            status_icon = "✅" if "healthy" in container.get("status", "") else "⚠️"
            print(f"   {status_icon} {container['name']}: {container['status']}")

        # APIs
        endpoints = self.results["apis"].get("endpoints", [])
        successful_apis = sum(1 for ep in endpoints if ep.get("success", False))
        print(f"\n🌐 APIs: {successful_apis}/{len(endpoints)} opérationnelles")

        # Performance
        perf = self.results["performance"]
        print(f"\n⚡ Performance:")
        print(f"   • Taux de succès: {perf.get('success_rate', 0)*100:.1f}%")
        print(f"   • Requêtes/seconde: {perf.get('requests_per_second', 0)}")

        # Recommandations
        recommendations = self.results.get("recommendations", [])
        critical = sum(1 for r in recommendations if r["type"] == "critical")
        warnings = sum(1 for r in recommendations if r["type"] == "warning")

        print(f"\n💡 Recommandations:")
        print(f"   • Critiques: {critical}")
        print(f"   • Avertissements: {warnings}")
        print(f"   • Total: {len(recommendations)}")

        if critical > 0:
            print("\n🚨 ACTIONS CRITIQUES REQUISES:")
            for rec in recommendations:
                if rec["type"] == "critical":
                    print(f"   • {rec['title']}: {rec['action']}")

async def main():
    """Fonction principale"""
    auditor = OSINTSystemAuditor()
    results = await auditor.run_full_audit()

    # Afficher le résumé
    auditor.print_summary()

    # Sauvegarder le rapport complet
    with open("audit_report.json", "w") as f:
        json.dump(results, f, indent=2)

    print(f"\n📄 Rapport complet sauvegardé: audit_report.json")
    return results

if __name__ == "__main__":
    asyncio.run(main())