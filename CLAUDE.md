# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Context

This is an OSINT (Open Source Intelligence) framework designed with a modular microservices architecture. The framework is intended to be orchestrated by Claude Code via the Model Context Protocol (MCP) and deployed using Docker containers.

## Planned Architecture

The framework follows a microservices pattern with these key components:

- **Orchestration Layer**: Claude/MCP coordination at the top level
- **OSINT Services**: Dockerized modules for specific intelligence gathering tasks
- **Data Infrastructure**: PostgreSQL for metadata, Redis for caching, S3 for reports
- **Security & Monitoring**: Centralized logging, health checks, and secret management

### Key Architectural Patterns

- **Publisher/Subscriber**: Event-driven communication between modules
- **Module Registry**: Dynamic module management inspired by Recon-ng
- **API Gateway**: Single entry point with centralized authentication
- **Stateless Design**: Enables horizontal scaling and hot module replacement

## Planned Directory Structure

```
modules/osint/          # OSINT collection modules
modules/mcp/            # MCP servers for Claude integration
orchestrator/           # Multi-agent orchestration logic
docker/                 # Container configurations
services/gateway/       # API gateway service
```

## Technology Stack

- **Backend**: Python 3.11+, FastMCP, FastAPI, Docker
- **Database**: PostgreSQL, Redis
- **Frontend**: React.js with Material-UI (planned)
- **Security**: HashiCorp Vault, Docker Secrets
- **Monitoring**: Prometheus, structured logging

## Critical Security Rules

- NEVER expose sensitive data in logs
- Respect legal and ethical OSINT boundaries
- Always validate sources before exploitation
- Use Docker Secrets for API key management
- Implement proper data anonymization for GDPR compliance

## Planned Commands

```bash
# Infrastructure
docker-compose up osint-stack          # Launch full infrastructure
docker-compose up --scale collector=3  # Scale specific services

# MCP Integration
mcp-cli start-server osint-server      # Start MCP server
claude-orchestrator run-analysis       # Launch OSINT analysis

# Development
docker build -t osint/base .           # Build base OSINT image
docker run osint/github --target example.com  # Run specific module
```

## Sub-Agent Orchestration

The framework uses specialized sub-agents:

- **osint-coordinator**: Primary coordination and planning
- **data-collector**: Passive information gathering from public sources
- **analyzer**: Multi-source correlation and enrichment
- **reporter**: Intelligence report generation

## Module Development Guidelines

Each OSINT module should:
- Inherit from the base OSINT Docker image
- Expose a standardized JSON API
- Implement proper rate limiting for external APIs
- Include health checks and monitoring endpoints
- Follow stateless design principles
- Handle API key rotation gracefully

## Supported OSINT Sources

Planned modules include:
- GitHub API for repository and user intelligence
- Shodan for infrastructure reconnaissance
- DNS/WHOIS for domain intelligence
- Social media APIs for public information gathering
- Certificate transparency logs
- Have I Been Pwned for breach data

## Development Status

This repository currently contains architectural documentation. The actual implementation should follow the modular microservices design outlined in the planning documents.