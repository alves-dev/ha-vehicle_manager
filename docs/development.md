# Desenvolvimento

Requer Python 3.12+ e Home Assistant instalado para execução da integração. A lógica pura de domínio fica em `models.py`; persistência em `storage.py`.

## Verificações locais

```sh
python -m compileall -q custom_components/vehicle_manager
pytest -q
python3 /home/alves-dev/projects/others/infra/skills/home-assistant-integration-standards/scripts/validate_integration_structure.py . --domain vehicle_manager
```

Antes de testar no HA local, leia `AGENTS.md` e [local-home-assistant.md](local-home-assistant.md). `dev/start-ha.sh` e `dev/stop-ha.sh` controlam o container compartilhado `hass-dev-homeassistant`; `dev/deploy-to-ha.sh` publica esta integração na configuração montada.
