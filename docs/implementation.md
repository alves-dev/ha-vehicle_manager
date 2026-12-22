# Implementação

O domínio de dados vive no `Repository` SQLite. O painel autenticado usa a API HTTP interna; entidades e serviço chamam a mesma camada de persistência. O banco é `vehicle_manager/vehicle.db`, sob o diretório de configuração do Home Assistant.

## Decisões para a primeira versão

- Serviço público: `vehicle_manager.update_mileage`, alinhado ao domínio técnico da integração.
- Serviço público `vehicle_manager.record_fuel_price` registra preços de gasolina ou etanol em BRL/L, com data e origem opcional. A integração mantém histórico e expõe `Gasoline Price` e `Ethanol Price` como sensores globais no dispositivo filho `Fuel Prices`, sob o dispositivo de serviço `Vehicle Manager`; cada sensor informa a data e a origem do último preço.
- Um custo pode não ter tags, pois o esquema da SDD não exige vínculo. Para evitar duplicidades, a integração rejeita outro custo com o mesmo veículo, data e valor; as tags não participam dessa comparação.
- IDs inteiros estáveis do banco definem `unique_id` das entidades; mudanças de marca/modelo não criam novas entidades.
- Ano aceito entre 1886 e dois anos além do ano corrente.
- O serviço `update_mileage` recebe veículo e quilometragem; a integração grava automaticamente a data/hora UTC da chamada. Leituras retroativas não são aceitas pela interface pública e valores menores são recusados. O timestamp existente no banco continua sendo usado para ordenar o histórico e as médias.
- A aba Mileage lista o histórico por veículo e permite excluir somente a leitura mais recente. A exclusão restaura a quilometragem anterior e recalcula médias e manutenção; uma manutenção concluída cuja linha de base coincidia com a leitura removida é rebased para a leitura anterior.
- A limpeza do registro de entidades reconhece IDs com sufixos de tamanho variável, incluindo os sensores de consumo e médias.
- Leituras retroativas são recusadas; se dados históricos já tiverem regressão de quilometragem na janela, os sensores de média ficam `unknown` e indicam o histórico inconsistente.
- Migrations são aditivas e versionadas em `schema_version`; a versão 1 cria o schema inicial, a versão 2 adiciona os consumos opcionais em cidade/rodovia (`km/L`), a versão 3 preenche as linhas de base de manutenções ainda não concluídas, a versão 4 cria o histórico de manutenções e a versão 5 cria o histórico de preços de combustível.
- O painel e os nomes/atributos exibidos pelas entidades usam inglês. O painel mostra marca, versão e adapta o logo ao tema do Home Assistant.
- O consumo urbano e rodoviário é disponibilizado em sensores próprios (`km/L`), sem duplicação nos atributos do sensor de odômetro.
- As médias são calculadas sobre janelas móveis de 6, 12 e 3 meses, respectivamente; datas de análise e de cobertura dos dados ficam nos atributos de cada sensor.
- Sensores estimam o combustível urbano por dia, semana e mês dividindo cada média de distância pelo consumo urbano cadastrado (`km/L`); sem consumo urbano ou histórico suficiente, o estado fica desconhecido. Os atributos incluem a eficiência usada e o período de análise.
- O sensor `Annual Mileage` expõe no estado a quilometragem estimada do ano corrente e, no atributo `mileage_by_year`, uma lista com `year`, `km` e `coverage` (`full` ou `partial`) para cada ano calculável. Os limites anuais são interpolados entre leituras reais; os anos sem cobertura suficiente são omitidos.
- O sensor `Expenses` expõe no estado o total distinto dos custos do veículo (`BRL`). Os atributos mantêm `categories` com `tag`, `total` e `percentage`, e incluem `years`, `expenses_by_year` (`year`, `total`) e `categories_by_year` (`tag`, `total`, `by_year`), além de `untagged_total` e `untagged_by_year` (`year`, `total`). O percentual é calculado sobre a soma dos totais por tag; como um custo pode ter várias tags, os totais por tag e por categoria/ano podem somar mais que o total distinto do estado, conforme a regra de agregação da SDD. O resumo é atualizado após cada inclusão, edição ou exclusão de custo ou tag.
- O sensor `Estimated Daily Fuel Cost` estima o custo diário como média urbana de km/dia dividida pelo consumo urbano cadastrado (`km/L`) e multiplicada pelo preço mais recente da gasolina. Sem algum desses dados, o estado fica desconhecido; os atributos informam a fórmula, os valores usados e o período da média.
- O sensor `Daily Vehicle Cost` soma o custo médio diário das despesas registradas nos últimos 12 meses ao custo diário estimado da gasolina. Como abastecimentos não são registrados nas despesas, a gasolina é adicionada separadamente; os atributos explicam a fórmula e detalham cada parcela.
- O sensor `Cost per Kilometer` divide os gastos reais registrados nos últimos 12 meses pela distância calculada a partir do histórico de odômetro na janela móvel de 12 meses. Sem distância acompanhada no período, o estado fica desconhecido; os atributos informam a fórmula, os valores e as datas de cobertura.
- Manutenções começam com linha de base na data e quilometragem atuais. A primeira leitura de odômetro preenche o alvo por km que ainda não podia ser calculado; editar intervalos recalcula os alvos a partir da linha de base, sem marcar a manutenção como concluída.
- Lembretes de manutenção permanecem recorrentes. Ao marcar um como concluído, a integração adiciona um evento ao histórico com nome, data, descrição e quilometragem atual disponível, e inicia o próximo ciclo. Também é possível registrar uma manutenção manual com veículo, nome, data, descrição e quilometragem opcional. O histórico é exibido no painel e não cria entidades Home Assistant.

## API do painel

API autenticada em `/api/vehicle_manager/{vehicles,maintenance,maintenance_history,tags,expenses,years,mileage}`. O backend valida todos os campos e executa operações SQLite fora do event loop. O painel não recebe acesso ao arquivo do banco.

A API apresenta operações CRUD do escopo: veículos (com confirmação pelo nome marca + modelo), lembretes e conclusão de manutenções, inclusão e listagem do histórico de manutenções, tags, custos e listagem financeira por ano/página com 20 linhas. Exclusões vinculadas falham sem alteração parcial.

## Limites conhecidos

Esta implementação inicial não cria serviços de administração de manutenção/custos, não faz consulta FIPE, não cria dashboards e não inclui gráficos. A tabela de custos é paginada e pode ser filtrada por ano. Totais analíticos permanecem a cargo dos dashboards nativos.
