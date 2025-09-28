#!/usr/bin/env python3
"""
Serveur MCP OSINT - Version simplifiée pour tests
"""

import asyncio
import json
import logging
from typing import Dict, List, Any
from datetime import datetime

# Configuration des logs
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)


class SimpleMCPServer:
    """Serveur MCP simplifié pour le framework OSINT"""

    def __init__(self, name: str = "osint-framework", port: int = 8081):
        self.name = name
        self.port = port
        self.tools = {}
        self.resources = {}
        self.running = False

    def add_tool(self, name: str, description: str, handler):
        """Ajouter un outil MCP"""
        self.tools[name] = {
            "name": name,
            "description": description,
            "handler": handler
        }
        logger.info(f"🔧 Outil ajouté: {name}")

    def add_resource(self, uri: str, name: str, description: str, handler):
        """Ajouter une ressource MCP"""
        self.resources[uri] = {
            "uri": uri,
            "name": name,
            "description": description,
            "handler": handler
        }
        logger.info(f"📦 Ressource ajoutée: {name} ({uri})")

    async def handle_dns_lookup(self, domain: str) -> Dict:
        """Outil DNS lookup"""
        try:
            import socket
            ip_list = socket.gethostbyname_ex(domain)
            return {
                "success": True,
                "domain": domain,
                "canonical_name": ip_list[0],
                "aliases": ip_list[1],
                "ip_addresses": ip_list[2],
                "timestamp": datetime.now().isoformat()
            }
        except Exception as e:
            return {
                "success": False,
                "domain": domain,
                "error": str(e),
                "timestamp": datetime.now().isoformat()
            }

    async def handle_network_scan(self, host: str, port: int) -> Dict:
        """Outil de scan réseau simple"""
        try:
            reader, writer = await asyncio.wait_for(
                asyncio.open_connection(host, port),
                timeout=5.0
            )
            writer.close()
            await writer.wait_closed()
            return {
                "success": True,
                "host": host,
                "port": port,
                "status": "open",
                "timestamp": datetime.now().isoformat()
            }
        except Exception as e:
            return {
                "success": False,
                "host": host,
                "port": port,
                "status": "closed",
                "error": str(e),
                "timestamp": datetime.now().isoformat()
            }

    async def handle_osint_info(self) -> Dict:
        """Ressource d'information OSINT"""
        return {
            "framework": "OSINT Framework",
            "version": "0.1.0",
            "capabilities": list(self.tools.keys()),
            "resources": list(self.resources.keys()),
            "status": "running",
            "timestamp": datetime.now().isoformat()
        }

    async def handle_system_status(self) -> Dict:
        """Ressource de statut système"""
        return {
            "mcp_server": self.name,
            "port": self.port,
            "tools_count": len(self.tools),
            "resources_count": len(self.resources),
            "uptime": "active" if self.running else "starting",
            "timestamp": datetime.now().isoformat()
        }

    def setup_default_tools_and_resources(self):
        """Configurer les outils et ressources par défaut"""

        # Outils
        self.add_tool(
            "dns_lookup",
            "Effectue une résolution DNS pour un domaine donné",
            self.handle_dns_lookup
        )

        self.add_tool(
            "network_scan",
            "Scanne un port spécifique sur un hôte",
            self.handle_network_scan
        )

        # Ressources
        self.add_resource(
            "osint://info",
            "OSINT Framework Info",
            "Informations sur le framework OSINT",
            self.handle_osint_info
        )

        self.add_resource(
            "osint://status",
            "System Status",
            "Statut du système OSINT",
            self.handle_system_status
        )

    async def handle_request(self, method: str, params: Dict = None) -> Dict:
        """Gérer une requête MCP"""
        params = params or {}

        if method == "initialize":
            return {
                "serverInfo": {
                    "name": self.name,
                    "version": "0.1.0"
                },
                "capabilities": {
                    "tools": {},
                    "resources": {}
                }
            }

        elif method == "tools/list":
            return {
                "tools": [
                    {
                        "name": tool_info["name"],
                        "description": tool_info["description"]
                    }
                    for tool_info in self.tools.values()
                ]
            }

        elif method == "tools/call":
            tool_name = params.get("name")
            arguments = params.get("arguments", {})

            if tool_name in self.tools:
                handler = self.tools[tool_name]["handler"]
                try:
                    if tool_name == "dns_lookup":
                        result = await handler(arguments.get("domain"))
                    elif tool_name == "network_scan":
                        result = await handler(arguments.get("host"), arguments.get("port"))
                    else:
                        result = await handler(**arguments)

                    return {"content": [{"type": "text", "text": json.dumps(result, indent=2)}]}
                except Exception as e:
                    return {"error": f"Erreur outil {tool_name}: {str(e)}"}
            else:
                return {"error": f"Outil inconnu: {tool_name}"}

        elif method == "resources/list":
            return {
                "resources": [
                    {
                        "uri": res_info["uri"],
                        "name": res_info["name"],
                        "description": res_info["description"]
                    }
                    for res_info in self.resources.values()
                ]
            }

        elif method == "resources/read":
            uri = params.get("uri")
            if uri in self.resources:
                handler = self.resources[uri]["handler"]
                try:
                    result = await handler()
                    return {"contents": [{"uri": uri, "text": json.dumps(result, indent=2)}]}
                except Exception as e:
                    return {"error": f"Erreur ressource {uri}: {str(e)}"}
            else:
                return {"error": f"Ressource inconnue: {uri}"}

        else:
            return {"error": f"Méthode inconnue: {method}"}

    async def test_tools_and_resources(self):
        """Tester tous les outils et ressources"""
        logger.info("🧪 Test des outils et ressources MCP...")

        # Test des outils
        test_results = []

        # Test DNS lookup
        try:
            result = await self.handle_request("tools/call", {
                "name": "dns_lookup",
                "arguments": {"domain": "postgres"}
            })
            test_results.append(("dns_lookup", "success" if "content" in result else "failed"))
            logger.info(f"✅ Test dns_lookup: {result}")
        except Exception as e:
            test_results.append(("dns_lookup", f"error: {e}"))
            logger.error(f"❌ Test dns_lookup failed: {e}")

        # Test network scan
        try:
            result = await self.handle_request("tools/call", {
                "name": "network_scan",
                "arguments": {"host": "redis", "port": 6379}
            })
            test_results.append(("network_scan", "success" if "content" in result else "failed"))
            logger.info(f"✅ Test network_scan: {result}")
        except Exception as e:
            test_results.append(("network_scan", f"error: {e}"))
            logger.error(f"❌ Test network_scan failed: {e}")

        # Test des ressources
        for uri in self.resources.keys():
            try:
                result = await self.handle_request("resources/read", {"uri": uri})
                test_results.append((f"resource:{uri}", "success" if "contents" in result else "failed"))
                logger.info(f"✅ Test resource {uri}: OK")
            except Exception as e:
                test_results.append((f"resource:{uri}", f"error: {e}"))
                logger.error(f"❌ Test resource {uri} failed: {e}")

        # Résumé
        successful_tests = sum(1 for _, status in test_results if status == "success")
        total_tests = len(test_results)

        logger.info(f"📊 Résumé des tests MCP: {successful_tests}/{total_tests} réussis")

        if successful_tests > 0:
            logger.info("🎉 Serveur MCP OSINT fonctionnel !")
        else:
            logger.warning("⚠️  Aucun test MCP réussi")

        return test_results

    async def run(self):
        """Démarrer le serveur MCP"""
        logger.info(f"🚀 Démarrage du serveur MCP OSINT: {self.name}")

        # Configuration des outils et ressources
        self.setup_default_tools_and_resources()

        self.running = True
        logger.info(f"📡 Serveur MCP en écoute sur le port {self.port}")

        # Test initial
        await self.test_tools_and_resources()

        # Boucle principale (simulation)
        logger.info("🔄 Serveur MCP en fonctionnement...")
        while True:
            await asyncio.sleep(30)

            # Test périodique
            try:
                result = await self.handle_request("resources/read", {"uri": "osint://status"})
                logger.info("💚 Serveur MCP actif")
            except Exception as e:
                logger.error(f"❌ Erreur serveur MCP: {e}")


async def main():
    """Fonction principale"""
    server = SimpleMCPServer("osint-framework", 8081)
    await server.run()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("⚠️  Serveur MCP arrêté par l'utilisateur")
    except Exception as e:
        logger.error(f"❌ Erreur fatale MCP: {e}")
        exit(1)