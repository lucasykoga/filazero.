# FilaZero — MVP funcional

Aplicação web responsiva para gerenciamento de filas, baseada na proposta do TCC FilaZero.

## O que está implementado

- Página pública com listagem de filas ativas.
- Entrada na fila por link ou QR Code.
- Geração de protocolo individual.
- Acompanhamento de posição e status com atualização automática a cada 5 segundos.
- Painel administrativo protegido por login.
- Criação, pausa e encerramento de filas.
- Chamada do próximo usuário em ordem FIFO.
- Atualização para concluído, ausente ou cancelado.
- Indicadores básicos do dia.
- Registro de operações administrativas (auditoria).
- Perfis de acesso (`admin`, `manager`, `attendant`).
- Banco SQLite criado automaticamente.
- Layout responsivo para celular e computador.

## Requisitos

- Python 3.10 ou superior.

## Instalação

### Windows (PowerShell)

```powershell
cd filazero
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
py app.py
```

### Linux / macOS

```bash
cd filazero
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python app.py
```

Acesse: http://127.0.0.1:5000

## Acesso inicial de demonstração

- E-mail: `admin@filazero.com`
- Senha: `FilaZero@123`

O banco e os dados iniciais são criados na primeira execução.

## Como testar

1. Entre no painel em `/login`.
2. Abra a fila de demonstração ou crie uma nova.
3. Clique em **QR Code** e abra o link gerado em outra aba ou celular.
4. Entre na fila informando um nome.
5. Volte ao painel e clique em **Chamar próximo**.
6. Observe o status ser atualizado na página do protocolo.
7. Finalize o atendimento como concluído, ausente ou cancelado.

## Estrutura

```text
filazero/
├── app.py
├── requirements.txt
├── README.md
├── filazero.db          # criado automaticamente na primeira execução
├── templates/
│   ├── base.html
│   ├── index.html
│   ├── login.html
│   ├── join.html
│   ├── ticket.html
│   ├── admin.html
│   ├── queue_detail.html
│   ├── qr.html
│   └── error.html
└── static/
    ├── css/style.css
    ├── js/app.js
    └── qrcodes/         # QR Codes gerados em tempo de execução
```

## Relação com o TCC

O MVP contempla os fluxos essenciais descritos no documento: ingresso por QR Code, protocolo, acompanhamento da posição, painel administrativo, convocação, atualização de status, segurança por perfis e inclusão assistida pelo atendente (o atendente pode cadastrar a pessoa no lugar dela usando o mesmo formulário público no dispositivo do estabelecimento).

## Limitações e próximos passos antes de uso real

Este é um MVP acadêmico/funcional, não uma implantação de produção. Antes de atender pessoas reais, é necessário:

- Trocar a chave secreta e remover credenciais padrão.
- Implementar proteção CSRF, limitação de tentativas de login e política de senhas.
- Configurar HTTPS e hospedagem segura.
- Rever permissões e criar telas de gestão de usuários.
- Definir política de privacidade, retenção e exclusão de dados conforme a LGPD.
- Implementar notificações externas (e-mail/SMS/push), com consentimento.
- Realizar testes de segurança, carga, acessibilidade e usabilidade.
- Planejar backup, monitoramento e contingência.
- Validar a regra de prioridades legais e procedimentos específicos de cada estabelecimento.

A posição é atualizada por consulta periódica ao servidor. Não há envio de push em segundo plano neste MVP.
