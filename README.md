# IBM MQ Cluster with Promoter Application

A comprehensive IBM MQ cluster setup with a web-based promoter application for managing message queue operations across multiple queue managers.

## 🏗️ Architecture

This project consists of:
- **4 Queue Managers** (QM1, QM2, QM3, QM4) - IBM MQ instances for message handling
- **MQ Web Console** (MQWEB) - Web interface for MQ management
- **MQ Promoter** - Custom Flask application for promoting messages across queue managers
- **Monitoring Stack** - Prometheus, Grafana, Node Exporter, cAdvisor
- **Logging Stack** - ELK (Elasticsearch, Logstash, Kibana)

## 📋 Prerequisites

- Docker and Docker Compose
- Python 3.8+ (for local development)
- IBM MQ knowledge
- At least 8GB RAM for running all services

## 🚀 Quick Start

### 1. Clone the Repository

```bash
git clone <repository-url>
cd mq-project-bits-Promoter
```

### 2. Configure Environment Variables

Copy the example environment file and update with your credentials:

```bash
cp .env.example .env
```

Edit `.env` and replace all `<your-*-password>` and `<your-secret-key>` placeholders with actual values.

### 3. SSL Certificates Setup

Generate or place your SSL certificates in the respective directories:
- `docker/qm1/ssl/`
- `docker/qm2/ssl/`
- `docker/qm3/ssl/`
- `docker/qm4/ssl/`
- `docker/mqweb/ssl/`

**Note:** SSL certificates are not included in the repository for security reasons.

### 4. Start the Services

```bash
docker-compose up -d
```

### 5. Access the Applications

- **MQ Promoter**: http://localhost:4567
- **MQ Web Console**: https://localhost:9443/ibmmq/console
- **Grafana**: http://localhost:3000
- **Prometheus**: http://localhost:9090
- **Kibana**: http://localhost:5601
- **Elasticsearch**: http://localhost:9200

## 🔧 Configuration

### Queue Managers

Each queue manager (QM1-QM4) has its own:
- Configuration file: `docker/qm*/config.mqsc`
- Dockerfile: `docker/qm*/Dockerfile`
- SSL certificates: `docker/qm*/ssl/`

### MQ Promoter Application

The promoter application is located in `mq_promoter/` directory:
- `app.py` - Main Flask application
- `config.py` - Configuration settings
- `mq_client.py` - IBM MQ REST API client
- `promote.py` - Message promotion logic
- `validation.py` - Input validation

## 📊 Monitoring

### Grafana Dashboards

Pre-configured dashboards are available in `monitoring/grafana/dashboards/`:
- Container metrics (CPU, Memory, Network, Disk)
- MQ-specific metrics

Default Grafana credentials:
- Username: `admin`
- Password: Set in `.env` file

### Prometheus

Prometheus configuration is in `monitoring/prometheus.yml`. It scrapes metrics from:
- Node Exporter (system metrics)
- cAdvisor (container metrics)

## 📝 Logging

Logs are collected and stored in the `logs/` directory and can be viewed through Kibana.

## 🔒 Security Notes

**IMPORTANT:** Never commit sensitive information to Git:
- `.env` file contains passwords and secrets
- SSL certificates (`.p12`, `.kdb`, `.sth`, etc.)
- User data files (`mq_promoter/static/users`, `mq_promoter/static/groups`)

These are automatically excluded via `.gitignore`.

## 🛠️ Development

### Local Development Setup

1. Navigate to the promoter directory:
```bash
cd mq_promoter
```

2. Create a virtual environment:
```bash
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
```

3. Install dependencies:
```bash
pip install -r requirements.txt
```

4. Run the application:
```bash
python app.py
```

## 📦 Project Structure

```
mq-project-bits-Promoter/
├── docker/                    # Docker configurations
│   ├── qm1/                  # Queue Manager 1
│   ├── qm2/                  # Queue Manager 2
│   ├── qm3/                  # Queue Manager 3
│   ├── qm4/                  # Queue Manager 4
│   ├── mqweb/                # MQ Web Console
│   └── mqpromoter/           # Promoter application Docker
├── mq_promoter/              # Promoter application source
│   ├── static/               # Static files (CSS, JS)
│   ├── templates/            # HTML templates
│   ├── app.py               # Main application
│   ├── config.py            # Configuration
│   └── requirements.txt     # Python dependencies
├── monitoring/               # Monitoring configurations
│   ├── grafana/             # Grafana dashboards
│   └── prometheus.yml       # Prometheus config
├── logs/                    # Application logs
├── docker-compose.yaml      # Docker Compose configuration
├── .env.example            # Environment variables template
└── README.md               # This file
```

## 🧪 Testing

Performance testing script is available:
```bash
python perf_test.py
```

See `README_PERF_TEST.md` for detailed testing documentation.

## 🤝 Contributing

1. Create a feature branch
2. Make your changes
3. Test thoroughly
4. Submit a pull request

## 📄 License

[Add your license information here]

## 👥 Authors

[Add author information here]

## 🆘 Support

For issues and questions, please open an issue in the repository.
