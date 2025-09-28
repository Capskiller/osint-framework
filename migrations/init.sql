-- Script d'initialisation PostgreSQL pour le framework OSINT
-- Ce script est exécuté au premier démarrage du container PostgreSQL

-- Configuration de l'encodage et des locales
SET client_encoding = 'UTF8';

-- Création des extensions nécessaires
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS "pgcrypto";
CREATE EXTENSION IF NOT EXISTS "pg_trgm";
CREATE EXTENSION IF NOT EXISTS "unaccent";

-- Configuration des paramètres PostgreSQL pour l'optimisation
ALTER SYSTEM SET shared_preload_libraries = 'pg_stat_statements';
ALTER SYSTEM SET track_activity_query_size = 2048;
ALTER SYSTEM SET log_statement = 'all';
ALTER SYSTEM SET log_duration = on;
ALTER SYSTEM SET log_min_duration_statement = 1000; -- Log queries > 1s

-- Fonction pour générer des IDs uniques
CREATE OR REPLACE FUNCTION generate_correlation_id()
RETURNS text AS $$
BEGIN
    RETURN 'osint_' || lower(replace(uuid_generate_v4()::text, '-', ''));
END;
$$ LANGUAGE plpgsql;

-- Fonction pour nettoyer automatiquement les données expirées
CREATE OR REPLACE FUNCTION cleanup_expired_data()
RETURNS void AS $$
DECLARE
    retention_days INTEGER := 30;
    log_retention_days INTEGER := 7;
BEGIN
    -- Nettoyage des résultats OSINT anciens (soft delete)
    UPDATE osint_results
    SET is_deleted = TRUE,
        deleted_at = NOW(),
        deleted_by = 'system_cleanup'
    WHERE created_at < NOW() - INTERVAL '1 day' * retention_days
    AND is_deleted = FALSE;

    -- Nettoyage des logs anciens (suppression définitive)
    DELETE FROM system_logs
    WHERE created_at < NOW() - INTERVAL '1 day' * log_retention_days;

    -- Log de l'opération
    INSERT INTO system_logs (level, message, metadata, created_at)
    VALUES ('INFO', 'Cleanup automatique des données expirées',
            json_build_object(
                'retention_days', retention_days,
                'log_retention_days', log_retention_days,
                'execution_time', NOW()
            ), NOW());
END;
$$ LANGUAGE plpgsql;

-- Table pour les logs système
CREATE TABLE IF NOT EXISTS system_logs (
    id SERIAL PRIMARY KEY,
    level VARCHAR(20) NOT NULL DEFAULT 'INFO',
    message TEXT NOT NULL,
    metadata JSONB,
    correlation_id VARCHAR(100) DEFAULT generate_correlation_id(),
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

-- Index pour les performances sur les logs
CREATE INDEX IF NOT EXISTS idx_system_logs_level_created
ON system_logs(level, created_at);
CREATE INDEX IF NOT EXISTS idx_system_logs_correlation
ON system_logs(correlation_id);
CREATE INDEX IF NOT EXISTS idx_system_logs_metadata
ON system_logs USING GIN(metadata);

-- Table pour la configuration système
CREATE TABLE IF NOT EXISTS system_config (
    key VARCHAR(255) PRIMARY KEY,
    value JSONB NOT NULL,
    description TEXT,
    is_encrypted BOOLEAN DEFAULT FALSE,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_by VARCHAR(255)
);

-- Configuration par défaut
INSERT INTO system_config (key, value, description) VALUES
('data_retention_days', '30', 'Nombre de jours de rétention des données OSINT'),
('log_retention_days', '7', 'Nombre de jours de rétention des logs système'),
('max_concurrent_investigations', '10', 'Nombre maximum d''investigations simultanées'),
('default_rate_limit', '100', 'Limite de requêtes par heure par défaut')
ON CONFLICT (key) DO NOTHING;

-- Fonction trigger pour mettre à jour updated_at automatiquement
CREATE OR REPLACE FUNCTION update_updated_at_column()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- Vue pour les statistiques des investigations
CREATE OR REPLACE VIEW investigation_stats AS
SELECT
    DATE_TRUNC('day', created_at) as date,
    status,
    COUNT(*) as count,
    AVG(EXTRACT(EPOCH FROM (completed_at - started_at))/3600) as avg_duration_hours
FROM investigations
WHERE created_at >= NOW() - INTERVAL '30 days'
GROUP BY DATE_TRUNC('day', created_at), status
ORDER BY date DESC;

-- Vue pour les performances des modules
CREATE OR REPLACE VIEW module_performance AS
SELECT
    om.name,
    om.display_name,
    COUNT(or.id) as total_executions,
    COUNT(CASE WHEN or.success = TRUE THEN 1 END) as successful_executions,
    ROUND(AVG(or.execution_time), 2) as avg_execution_time,
    ROUND(
        (COUNT(CASE WHEN or.success = TRUE THEN 1 END)::FLOAT / COUNT(or.id)) * 100,
        2
    ) as success_rate_percent
FROM osint_modules om
LEFT JOIN osint_results or ON om.id = or.module_id
WHERE or.created_at >= NOW() - INTERVAL '7 days'
GROUP BY om.id, om.name, om.display_name
ORDER BY success_rate_percent DESC, total_executions DESC;

-- Fonction pour obtenir les statistiques système
CREATE OR REPLACE FUNCTION get_system_statistics()
RETURNS JSONB AS $$
DECLARE
    stats JSONB;
BEGIN
    SELECT jsonb_build_object(
        'investigations', jsonb_build_object(
            'total', (SELECT COUNT(*) FROM investigations),
            'active', (SELECT COUNT(*) FROM investigations WHERE status IN ('pending', 'running')),
            'completed_today', (SELECT COUNT(*) FROM investigations WHERE DATE(completed_at) = CURRENT_DATE)
        ),
        'targets', jsonb_build_object(
            'total', (SELECT COUNT(*) FROM targets),
            'scanned_today', (SELECT COUNT(*) FROM targets WHERE DATE(last_scanned) = CURRENT_DATE)
        ),
        'modules', jsonb_build_object(
            'total', (SELECT COUNT(*) FROM osint_modules),
            'active', (SELECT COUNT(*) FROM osint_modules WHERE status = 'active')
        ),
        'results', jsonb_build_object(
            'total', (SELECT COUNT(*) FROM osint_results),
            'successful', (SELECT COUNT(*) FROM osint_results WHERE success = TRUE),
            'today', (SELECT COUNT(*) FROM osint_results WHERE DATE(created_at) = CURRENT_DATE)
        ),
        'generated_at', NOW()
    ) INTO stats;

    RETURN stats;
END;
$$ LANGUAGE plpgsql;

-- Programmation du nettoyage automatique (nécessite pg_cron si disponible)
-- SELECT cron.schedule('cleanup-osint-data', '0 2 * * *', 'SELECT cleanup_expired_data();');

-- Log d'initialisation
INSERT INTO system_logs (level, message, metadata)
VALUES ('INFO', 'Base de données OSINT initialisée',
        json_build_object('version', '1.0.0', 'timestamp', NOW()));

-- Affichage des informations
DO $$
BEGIN
    RAISE NOTICE 'Base de données OSINT initialisée avec succès';
    RAISE NOTICE 'Extensions installées : uuid-ossp, pgcrypto, pg_trgm, unaccent';
    RAISE NOTICE 'Fonctions utilitaires créées';
    RAISE NOTICE 'Vues statistiques disponibles : investigation_stats, module_performance';
END
$$;