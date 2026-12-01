# Implementação

O domínio de dados vive no `Repository` SQLite. O painel autenticado usa a API HTTP interna; entidades e serviço chamam a mesma camada de persistência. O banco é `vehicle_manager/vehicle.db`, sob o diretório de configuração do Home Assistant.

## Decisões para a primeira versão

- Serviço público: `vehicle_manager.update_mileage`, alinhado ao domínio técnico da integração.
- Um custo pode não ter tags, pois o esquema da SDD não exige vínculo. Quando há várias tags, qualquer conflito de veículo + data + tag rejeita o lançamento inteiro.
- IDs inteiros estáveis do banco definem `unique_id` das entidades; mudanças de marca/modelo não criam novas entidades.
- Ano aceito entre 1886 e dois anos além do ano corrente.
- `recorded_at` ISO 8601 com fuso é preservado; a leitura atual é selecionada por horário registrado e id, e valores menores são sempre recusados.
- Migrations são aditivas e versionadas em `schema_version`; a versão 1 cria o schema inicial, a versão 2 adiciona os consumos opcionais em cidade/rodovia (`km/L`) e a versão 3 preenche as linhas de base de manutenções ainda não concluídas.
- O painel e os nomes/atributos exibidos pelas entidades usam inglês. O painel mostra marca, versão e adapta o logo ao tema do Home Assistant.
- O consumo urbano e rodoviário é disponibilizado em sensores próprios (`km/L`), sem duplicação nos atributos do sensor de odômetro.
- As médias são calculadas sobre janelas móveis de 6, 12 e 3 meses, respectivamente; datas de análise e de cobertura dos dados ficam nos atributos de cada sensor.
- Manutenções começam com linha de base na data e quilometragem atuais. A primeira leitura de odômetro preenche o alvo por km que ainda não podia ser calculado; editar intervalos recalcula os alvos a partir da linha de base, sem marcar a manutenção como concluída.

## API do painel

API autenticada em `/api/vehicle_manager/{vehicles,maintenance,tags,expenses,years,mileage}`. O backend valida todos os campos e executa operações SQLite fora do event loop. O painel não recebe acesso ao arquivo do banco.

A API apresenta operações CRUD do escopo: veículos (com confirmação pelo nome marca + modelo), manutenções e conclusão, tags, custos e listagem financeira por ano/página com 20 linhas. Exclusões vinculadas falham sem alteração parcial.

## Limites conhecidos

Esta implementação inicial não cria serviços de administração de manutenção/custos, não faz consulta FIPE, não cria dashboards e não inclui gráficos. A tabela de custos é paginada e pode ser filtrada por ano. Totais analíticos permanecem a cargo dos dashboards nativos.
