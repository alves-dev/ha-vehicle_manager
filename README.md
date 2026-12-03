# Vehicle Manager

![Version](https://img.shields.io/badge/Version-2026.12.4-41BDF5?style=flat-square)
![Home Assistant](https://img.shields.io/badge/Home%20Assistant-2026.9%2B-41BDF5?logo=homeassistant)
![Marketplace](https://img.shields.io/badge/Marketplace-Custom%20Repository-18BC9C?style=flat-square)

[![Open your Home Assistant instance and open a repository inside the Home Assistant Community Store.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=alves-dev&repository=ha-vehicle_manager&category=integration)

[![Quality Gate](https://sonar.alves-dev.com/api/project_badges/measure?project=ha-vehicle-manager&metric=alert_status)](https://sonar.alves-dev.com/dashboard?id=ha-vehicle-manager)
[![Coverage](https://sonar.alves-dev.com/api/project_badges/measure?project=ha-vehicle-manager&metric=coverage)](https://sonar.alves-dev.com/dashboard?id=ha-vehicle-manager)

Integração local para manter veículos, quilometragem, manutenções, custos e tags no Home Assistant. Os dados ficam em SQLite no diretório de configuração e são incluídos nos backups normais do Home Assistant.

## Recursos

- Painel no menu lateral para veículos, quilometragem, manutenções, custos e tags.
- Histórico de manutenção, com registro automático ao concluir lembretes e lançamentos manuais.
- Sensores de quilometragem atual e anual, médias diárias, semanais e mensais, consumo urbano estimado e gastos por categoria.
- Registro de preços de gasolina e etanol pelo serviço `vehicle_manager.record_fuel_price`, com sensores globais para o último preço de cada combustível.
- Sensor binário de manutenção para cada veículo.
- Serviço `vehicle_manager.update_mileage` para registrar leituras e automações.
- Cadastro de vários veículos, código FIPE manual, custos em BRL e tags múltiplas.
- Sem consulta externa, scraping ou criação automática de dashboards.

## Marketplace availability

Vehicle Manager está disponível como Marketplace custom repository e ainda não está no catálogo padrão. Adicione o repositório personalizado `https://github.com/alves-dev/ha-vehicle_manager` no Marketplace como conteúdo do tipo **Integration**. A instalação manual também é possível.

## Instalação

Na tela do Marketplace do Home Assistant, adicione `https://github.com/alves-dev/ha-vehicle_manager` como repositório personalizado do tipo **Integration** e instale **Vehicle Manager**. Reinicie o Home Assistant e adicione a integração em **Configurações → Dispositivos e serviços → Adicionar integração**. Só é permitido um Config Entry global.

<!-- ha-marketplace:exclude-start -->
Para Home Assistant 2026.9 e 2026.10, adicione `alves-dev/ha-vehicle_manager` como repositório personalizado do tipo **Integration** no HACS. Reinicie o Home Assistant e adicione **Vehicle Manager** em **Configurações → Dispositivos e serviços → Adicionar integração**.

### Instalação manual

Baixe ou clone este repositório e copie `custom_components/vehicle_manager` para `<config>/custom_components/vehicle_manager`, criando a pasta `custom_components` se necessário. Reinicie o Home Assistant e adicione **Vehicle Manager** em **Configurações → Dispositivos e serviços → Adicionar integração**.
<!-- ha-marketplace:exclude-end -->

## Uso

Abra **Veículos** no menu lateral para cadastrar veículos e gerenciar registros. A quilometragem é registrada por serviço; exemplo:

```yaml
action: vehicle_manager.update_mileage
data:
  vehicle_id: 1
  mileage: 120000
```

O horário do registro é definido pela integração no momento da chamada. Leituras abaixo da atual são rejeitadas. A aba **Mileage** lista os registros e permite excluir somente o mais recente para corrigir um erro. Use as entidades `sensor.*_mileage` e `binary_sensor.*_maintenance` nos dashboards nativos.

Registre preços de combustível com o serviço `vehicle_manager.record_fuel_price`. Informe `fuel_type` como `gasoline` ou `ethanol`, o preço por litro, a data e, opcionalmente, a origem. Os sensores **Gasoline Price** e **Ethanol Price** mostram o último preço e disponibilizam data e origem nos atributos.

## Documentação técnica

- [Decisões e comportamento implementado](docs/implementation.md)
- [Desenvolvimento e validação local](docs/development.md)
- [Ambiente Home Assistant local compartilhado](docs/local-home-assistant.md)
- [Compatibilidade](docs/compatibility.md)
