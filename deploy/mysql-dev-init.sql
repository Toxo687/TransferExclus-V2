-- MySQL de développement uniquement : l'utilisateur `trackdeck` peut créer/supprimer
-- les bases jetables de la suite de tests (trackdeck_test, trackdeck_test_*).
GRANT ALL PRIVILEGES ON `trackdeck\_test%`.* TO 'trackdeck'@'%';
FLUSH PRIVILEGES;
