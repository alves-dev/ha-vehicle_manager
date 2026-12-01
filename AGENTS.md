# Instruções do repositório

Integração Home Assistant `vehicle_manager`. Consulte `VEHICLE-MANAGER-SDD.md` e `docs/implementation.md` antes de mudar o comportamento de domínio.

- `dev/start-ha.sh` e `dev/stop-ha.sh` controlam a instância Docker compartilhada `hass-dev-homeassistant`.
- `dev/deploy-to-ha.sh` publica a integração nesta instância compartilhada.
- `docs/local-home-assistant.md` documenta o ambiente local; verifique as instruções antes de qualquer deploy.
- Não inclua o banco local, segredos ou credenciais no Git.
