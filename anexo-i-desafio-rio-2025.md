SMCT/SUBEI - Anexo I - Consulta Pública “Desafio Rio 2025”

# Desafio 10: Monitor Inteligente da Mobilidade

## Pergunta-chave

Como gerar e distribuir, em tempo real e em formato padronizado, informações sobre a operação do transporte público municipal — como previsões de chegada e alterações não planejadas — de modo a informar os usuários e subsidiar a atuação do órgão gestor?

## Órgão demandante

Secretaria Municipal de Transportes (SMTR)

## Descrição resumida do problema

A operação do transporte público frequentemente diverge do planejamento previsto, com atrasos, cancelamentos e mudanças de itinerário. Essas alterações, no entanto, não são registradas de forma estruturada nem comunicadas em tempo real aos usuários, comprometendo a previsibilidade do sistema e dificultando a atuação da gestão pública. A ausência de informações atualizadas também impede que os passageiros saibam quando o próximo veículo chegará, o que agrava a incerteza, sobretudo em horários críticos ou locais com baixa frequência.

## Descrição detalhada do problema

A operação do transporte público municipal está sujeita a variações frequentes em relação à programação planejada, causadas por fatores como congestionamentos, falhas operacionais, mudanças viárias, clima adverso e oscilações de demanda. Essas variações podem resultar em atrasos, viagens não realizadas, realocações de frota ou alterações de itinerário, afetando diretamente a confiabilidade do serviço prestado à população. Atualmente, a Secretaria Municipal de Transportes (SMTR) realiza o planejamento dos serviços com base no padrão GTFS estático, que descreve rotas, horários, frequências e pontos de parada previstos. A operação em campo é monitorada com base em dados de GPS, obtidas por meio de APIs já disponíveis. No entanto, não existe um processo automatizado que consolide essas fontes para detectar, registrar e classificar alterações operacionais em relação ao planejado. Tampouco há uma base padronizada de alertas que permita à gestão visualizar rapidamente o que deixou de ocorrer conforme o previsto. Além disso, as alterações que ocorrem na operação não são comunicadas em tempo real aos usuários, que continuam visualizando apenas os dados do planejamento original. Isso compromete a previsibilidade do sistema de transporte, especialmente em situações críticas, como cancelamentos de viagens, mudanças de rota ou atrasos significativos. Como resultado, o passageiro permanece sem qualquer previsibilidade real sobre a chegada do próximo veículo, mesmo nos casos em que há rastreamento por GPS, pois não há cálculo nem exposição pública da estimativa de chegada. Essa lacuna prejudica a experiência do usuário, que é forçado a esperar sem saber por quanto tempo, especialmente em locais mais afastados, turnos noturnos ou em dias de maior variabilidade operacional.

## Evidências do problema

Estima-se que cerca de 3 milhões de passageiros sejam impactados diariamente pela falta de informações atualizadas sobre a operação, considerando todos os modos sob regulação da SMTR (como ônibus convencionais, BRT, VLT e vans regulamentadas). Internamente, mais de 200 servidores e colaboradores das áreas de planejamento, fiscalização, atendimento ao público, inteligência e tecnologia da informação também são afetados pela ausência de uma base estruturada que concentre, em tempo oportuno, as alterações operacionais frente ao planejado.

## Já houve tentativas empreendidas para solucionar este desafio? Se sim, por que falharam?

A SMTR já possui uma API pública de dados de GPS dos veículos em operação, o que representa um avanço importante em termos de transparência e disponibilização de dados brutos. No entanto, não há hoje nenhuma base estruturada de informações operacionais em tempo real, tampouco iniciativas para informar os usuários sobre alterações não planejadas, como cancelamentos ou mudanças de itinerário. A publicação de um feed GTFS-realtime já foi considerada internamente, inclusive com vistas à integração com plataformas como Google Maps e Moovit. Contudo, a limitação de equipe técnica e a necessidade de evoluir as APIs existentes para o nível de padronização exigido têm adiado a implementação. Atualmente, a detecção de eventos operacionais é feita em D+1 ou H+3, por meio de apurações com base na tabela de viagens e em flags da tabela de GPS materializada no data lakehouse. Essas flags, porém, são imprecisas e desatualizadas, não sendo suficientes para compor uma lógica de alerta em tempo real. Os dados de GPS são materializados a cada hora, e os de viagens, duas vezes ao dia — uma frequência distante do ideal para fins de resposta rápida. Soluções mais automatizadas de detecção de anomalias por meio de machine learning chegaram a ser cogitadas, mas não evoluíram. Também houve iniciativas pontuais com foco na previsão de chegada, mas enfrentaram entraves técnicos, especialmente na validação dos modelos e em sua integração à stack atual da Prefeitura. Por fim, não há registro de tentativas fracassadas por barreiras contratuais, orçamentárias ou de pessoal técnico.

## Serviços ou Produtos esperados

- Módulo de geração de feeds GTFS-realtime: exibição, em tempo quase real, informações padronizadas sobre a operação do transporte público.
    - Geração contínua e automatizada dos três componentes obrigatórios do GTFS-realtime: Trip Updates, Vehicle Positions e Service Alerts;
    - Preferencialmente, suporte a extensão funcional para Trip Modifications, se tecnicamente viável;
    - Atualização frequente (idealmente a cada 30 segundos), com baixa latência;
    - Inclusão de estimativas de tempo de chegada aos pontos de parada diretamente no componente Trip Updates, com nível de precisão suficiente para orientar o deslocamento dos passageiros e permitir integração fluida com aplicativos de mobilidade por meio da API pública do feed GTFS-realtime.
- Módulo de detecção e registro automatizado de eventos operacionais: identificação e resposta à alterações não planejadas na operação.
    - Consolidação de eventos como atrasos, cancelamentos, mudanças de itinerário e realocações;
    - Geração automatizada desses eventos com base em machine learning, inteligência artificial ou regras de negócio predefinidas;
    - Armazenamento em base de dados estruturada e auditável, acessível à gestão e compatível com stack moderna de dados.
- Módulo de classificação e recomendação de alertas por IA: apoio a triagem e a priorização dos alertas gerados.
    - Análise de cada alerta gerado (preferencialmente por modelo distinto daquele que gerou o evento);
    - Estimativa de confiabilidade da detecção (grau de certeza/incerteza);
    - Sugestão sobre a conveniência ou não de comunicação ao público;
    - Avaliação automática do nível adequado de comunicação (ex: alerta genérico ou comunicação ativa a usuários afetados).
- Interface para o Centro de Controle Operacional (CCO): acompanhamento e validação humana dos alertas.
    - Interface web para visualização, triagem, convalidação ou rejeição dos alertas recomendados pela IA;
    - Registro completo das decisões humanas (aceitar, rejeitar ou ajustar), incluindo o nível de comunicação aprovado;
    - Mecanismo de retroalimentação contínua do modelo de IA, com base no histórico de decisões humanas (aprendizado supervisionado);
    - Canal de controle para ativação seletiva dos Service Alerts públicos ou comunicação ativa a usuários afetados;
    - Visualização de indicadores operacionais, como regularidade e pontualidade.
- Módulo de integração e interoperabilidade: conectividade com sistemas internos e externos.
    - APIs abertas para integração com outros sistemas da Prefeitura, operadores, apps e plataformas externas;
    - Possibilidade de envio de mensagens específicas aos usuários impactados, com base em dados de contato existentes (ex: disparo por WhatsApp via base da PCRJ).

## Características esperadas:

- Conformidade com o padrão GTFS-realtime;
- Atualizações frequentes (idealmente a cada 30 segundos), com baixa latência;
- Alta confiabilidade da solução;
- Interface amigável para técnicos da administração pública.

## Expectativas quanto à experiência dos usuários:

- Para o cidadão: acesso a informações confiáveis, atualizadas e compreensíveis sobre alterações no serviço de transporte, com previsibilidade e transparência. A API pública do GTFS-realtime permitirá integração direta com aplicativos já utilizados pela população, como Google Maps e Moovit, assegurando que o cidadão receba as estimativas de chegada e os alertas operacionais por meio dos canais que já conhece e utiliza em seu dia a dia;
- Para o gestor público: ferramenta estruturada de monitoramento em tempo real, com indicadores de regularidade, pontualidade e capacidade de resposta ágil às ocorrências operacionais.

## Características e Requisitos técnicos, operacionais e/ou funcionais:

- Abertura e independência tecnológica:
    - O código-fonte da solução deverá ser aberto, bem documentado e versionado, preferencialmente em repositório público (ex: GitHub ou GitLab), em conformidade com diretrizes de software livre ou código aberto;
    - Recomenda-se que backend seja preferencialmente desenvolvido em Python, linguagem amplamente utilizada em ambientes públicos e acadêmicos, com ampla comunidade e suporte para bibliotecas de ciência de dados, APIs e integração com bancos de dados;
    - A arquitetura da solução deve evitar a dependência de qualquer fornecedor específico, seja no backend, em ferramentas de IA, bancos de dados ou infraestrutura de nuvem. A Prefeitura deverá ser capaz de operar, evoluir e manter a solução de forma autônoma, com equipe própria ou terceiros capacitados, e deve poder migrar endpoints ou ambientes de execução para diferentes fornecedores de forma relativamente simples, sem necessidade de grandes alterações no código.
- Processamento e integração de dados
    - Integração com as APIs existentes da SMTR, especialmente a de GPS, e com o data lakehouse da PCRJ, que reúne informações históricas de GPS, GTFS e outros dados operacionais;
    - Capacidade de leitura contínua e ingestão de dados para alimentar modelos de detecção e geração de alertas;
    - Geração automatizada dos três componentes do GTFS-realtime conforme a especificação oficial (Protocol Buffers): Trip Updates, Vehicle Positions e Service Alerts;
    - Preferencialmente, inclusão de extensão funcional para Trip Modifications, se tecnicamente viável.
- Infraestrutura e desempenho
    - Infraestrutura escalável e modular, preferencialmente em ambiente de nuvem (idealmente GCP), mas com possibilidade de migração para AWS, Azure, infraestrutura municipal ou outro fornecedor, de forma relativamente simples;
    - Atualizações contínuas dos feeds e da base de alertas em ciclos curtos (idealmente a cada 30 segundos), com baixa latência;
    - Armazenamento de logs, decisões humanas e versões do modelo de IA, com capacidade de auditoria e versionamento;
    - Capacidade de funcionamento 24/7, com mecanismos de tolerância a falhas.
- Inteligência artificial e automação
    - Modelos de IA/ML para:
        - Detecção de eventos operacionais adversos (caso aplicável);
        - Classificação e recomendação de alertas (nível de confiabilidade e de criticidade);
        - Sugestão do nível de comunicação ao público (genérica ou individualizada);
    - Mecanismo de atualização contínua baseada em validação humana, com retroalimentação baseada nas decisões tomadas por operadores humanos;
    - Preferência por bibliotecas amplamente utilizadas e de código aberto, como Scikit-learn, TensorFlow, PyTorch ou similares.
- Interoperabilidade e comunicação externa
    - APIs preferencialmente RESTful, bem definidas, para integração com plataformas externas, como:
    - Aplicativos de mobilidade (Google Maps, Moovit, Jaé etc.);
    - Outros sistemas e APIs da PCRJ;
    - Conformidade com o padrão GTFS-realtime, com documentação técnica acessível e padronizada.
- Segurança, acesso e governança
    - Controle de acesso com autenticação e autorização por perfil de usuário, integrado ao ecossistema de IAM da PCRJ (ex: uso do login gov.br e/ou validação de domínio de e-mail institucional @prefeitura.rio);
    - Registro de todas as decisões tomadas e identificação dos responsáveis, com trilha de auditoria completa na interface do CCO;
    - Adoção de boas práticas de segurança da informação (criptografia em trânsito, proteção contra injeção, logs de acesso, segregação de ambientes etc.);
    - Compatibilidade com as políticas de governança de dados e tecnologia da informação da Prefeitura do Rio de Janeiro.
- Usabilidade e acessibilidade
    - Interface web responsiva, amigável e projetada para uso intensivo por operadores da gestão pública;
    - Ferramentas de triagem, filtragem e priorização de alertas;
    - Navegação intuitiva para validação, convalidação e reclassificação de eventos operacionais;
    - Acessibilidade compatível com diretrizes internacionais.
- Integração e replicabilidade
    - Sempre que tecnicamente viável, a solução deverá adotar uma arquitetura plug-and-play, facilitando sua integração com o data lakehouse da PCRJ, demais APIs públicas da Prefeitura do Rio de Janeiro e com outras fontes de dados públicas ou padronizadas;
    - A solução deverá privilegiar padrões abertos, documentação técnica clara e modularidade, de forma a facilitar sua replicação por outros municípios, com adaptações mínimas;
    - Espera-se que as integrações com os dados da PCRJ possam ser feitas sem dependência de transformações proprietárias, garantindo portabilidade e reutilização por diferentes entes públicos interessados em adotar o mesmo modelo.

## Indicadores de Resultado e Metas associadas

- Precisão dos alertas gerados pela IA
    - Indicador: Percentual de alertas cuja recomendação feita pela IA foi mantida (sem ajustes) pelos operadores humanos no processo de triagem.
    - Meta: Alcançar ao menos 85% de concordância entre a recomendação da IA e a decisão final humana após os primeiros 3 meses de operação.
- Tempo de chegada do alerta à triagem humana
    - Indicador: Tempo médio entre a ocorrência operacional relevante (ex: desvio detectado por GPS) e a disponibilização do alerta para triagem pelo operador humano, após avaliação automatizada da IA.
    - Meta: Garantir que 90% dos alertas relevantes estejam disponíveis para triagem humana em até 2 minutos após a ocorrência.
- Frequência e estabilidade das atualizações do GTFS-realtime
    - Indicador: Intervalo médio entre atualizações consecutivas do feed GTFS-realtime e percentual de disponibilidade do serviço durante o horário de operação.
    - Meta: Atualizações a cada 30 segundos ou menos, com disponibilidade mínima de 99% durante o horário operacional.
- Satisfação dos operadores com a ferramenta
    - Indicador: Nível médio de satisfação dos usuários internos da ferramenta (operadores da gestão pública), medido por pesquisa estruturada.
    - Meta: Obter nota média mínima de 8,0 em escala de 0 a 10, após 3 meses de uso contínuo.
- Precisão da estimativa de tempo de chegada nos pontos de parada
    - Indicador: Diferença média (em minutos) entre o tempo estimado de chegada fornecido no feed GTFS-realtime e o horário real de chegada do veículo ao ponto de parada.
    - Meta: Manter o erro médio de estimativa igual ou inferior a 2 minutos para 90% dos casos, nos principais pontos da rede monitorada.

## Impactos esperados no longo prazo

- Melhoria na experiência do usuário, com previsões de chegada mais precisas, redução do tempo de espera nos pontos e maior previsibilidade no deslocamento;
- Maior eficiência operacional, com monitoramento em tempo real e maior capacidade de 3. identificar e reagir rapidamente a falhas, atrasos e outros desvios em relação ao planejado;
- Aumento da confiança da população no sistema de transporte público, com acesso a informações atualizadas e úteis em situações de falhas ou alterações operacionais;
- Modernização da gestão pública, por meio da adoção plena do padrão GTFS-realtime, integração com outras plataformas públicas e privadas, e uso estruturado de inteligência artificial nos fluxos de supervisão;
- Redução de esforços manuais e retrabalho, com automação de processos de detecção e triagem de eventos, permitindo que recursos humanos sejam direcionados para ações estratégicas;
- Criação de uma base histórica estruturada de alertas operacionais, que possibilita análises retrospectivas, identificação de padrões críticos e embasamento para revisão de contratos e políticas públicas;
- Inovação institucional, com incorporação de tecnologias de IA, machine learning e interoperabilidade aberta, posicionando a SMTR como referência em gestão de mobilidade baseada em dados;
- Maior autonomia tecnológica da Prefeitura, com código aberto, arquitetura modular e possibilidade de manutenção e evolução por equipes internas ou fornecedores independentes;
- Fortalecimento da governança e da transparência, com rastreabilidade completa de decisões operacionais, trilha de auditoria, integração com o ecossistema de dados da PCRJ e conformidade com boas práticas de interoperabilidade.

## Informações complementares:

Os dados podem ser acessados no Datalake da prefeitura: <https://www.dados.rio/datalake> A API que exibe as posições dos ônibus em tempo real, podem ser acessados no link: <https://dados.mobilidade.rio/gps/sppo>
