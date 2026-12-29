-- Structure de ma base de supervision

CREATE TABLE mesures (
    id          BIGSERIAL PRIMARY KEY,
    horodatage  TIMESTAMPTZ NOT NULL,
    machine     TEXT NOT NULL,
    capteur     TEXT NOT NULL,
    valeur      DOUBLE PRECISION NOT NULL,
    unite       TEXT
);
-- Les requêtes de Grafana filtrent toujours par capteur et par période
CREATE INDEX idx_mesures_capteur_temps ON mesures (capteur, horodatage DESC);

CREATE TABLE alertes (
    id          BIGSERIAL PRIMARY KEY,
    horodatage  TIMESTAMPTZ NOT NULL DEFAULT now(),
    machine     TEXT NOT NULL,
    capteur     TEXT NOT NULL,
    niveau      TEXT NOT NULL,   -- attention, critique, derive, retour normal
    valeur      DOUBLE PRECISION,
    message     TEXT
);
CREATE INDEX idx_alertes_temps ON alertes (horodatage DESC);

-- Un seuil vide (NULL) veut dire : pas de contrôle de ce côté
CREATE TABLE seuils (
    capteur           TEXT PRIMARY KEY,
    unite             TEXT,
    minimum_physique  DOUBLE PRECISION,  -- en dehors : mesure impossible, rejetée
    maximum_physique  DOUBLE PRECISION,
    attention_min     DOUBLE PRECISION,
    attention_max     DOUBLE PRECISION,
    critique_min      DOUBLE PRECISION,
    critique_max      DOUBLE PRECISION,
    pente_max         DOUBLE PRECISION   -- variation maximale tolérée par minute
);

-- Vibrations : 4,5 et 7,1 mm/s sont des limites de zones souvent utilisées
-- pour les machines tournantes (norme ISO 10816).
INSERT INTO seuils VALUES
    ('temperature',     '°C',   -40, 200, NULL, 72,   NULL, 80,   1.0),
    ('vibrations',      'mm/s',   0,  50, NULL, 4.5,  NULL, 7.1,  NULL),
    ('pression',        'bar',    0,  25, 5.6,  6.5,  5.0,  7.0,  NULL),
    ('debit',           'm³/h',   0, 200, 40,   NULL, 30,   NULL, NULL),
    ('temperature_eau', '°C',   -10, 100, NULL, 35,   NULL, 40,   NULL);
