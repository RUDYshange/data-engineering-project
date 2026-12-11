#!/usr/bin/env python3
"""
Generates the Member 2 Day 1 Standup & Deliverables PDF Report.
Uses ReportLab to produce a structured, professional document for the team standup.
"""

import os
import sys
from reportlab.lib.pagesizes import letter
from reportlab.lib import colors
from reportlab.lib.units import inch
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak, KeepTogether, HRFlowable
)
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT, TA_JUSTIFY
from reportlab.pdfgen import canvas


class NumberedCanvas(canvas.Canvas):
    """Two-pass canvas to dynamically compute and render total page count."""
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._saved_page_states = []

    def showPage(self):
        self._saved_page_states.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        num_pages = len(self._saved_page_states)
        for state in self._saved_page_states:
            self.__dict__.update(state)
            self.draw_page_decorations(num_pages)
            super().showPage()
        super().save()

    def draw_page_decorations(self, page_count):
        self.saveState()
        self.setFont("Helvetica", 8)
        self.setFillColor(colors.HexColor("#4b5563"))
        
        # Header (pages > 1)
        if self._pageNumber > 1:
            self.drawString(36, 11 * inch - 30, "WTC CAPSTONE | Member 2 (Streaming & HVS) - Day 1 Standup Report")
            self.drawRightString(8.5 * inch - 36, 11 * inch - 30, "Milestone: Gate 1")
            self.setStrokeColor(colors.HexColor("#d1d5db"))
            self.setLineWidth(0.5)
            self.line(36, 11 * inch - 34, 8.5 * inch - 36, 11 * inch - 34)

        # Footer (all pages)
        self.setStrokeColor(colors.HexColor("#d1d5db"))
        self.setLineWidth(0.5)
        self.line(36, 38, 8.5 * inch - 36, 38)
        
        self.drawString(36, 26, "Branch: M2-Day1-Set-up | Repo: gitlab.wethinkco.de:boracjhb025/data-engineering-project-2024-group-11")
        page_str = f"Page {self._pageNumber} of {page_count}"
        self.drawRightString(8.5 * inch - 36, 26, page_str)
        self.restoreState()


def build_pdf(filename):
    doc = SimpleDocTemplate(
        filename,
        pagesize=letter,
        leftMargin=36,
        rightMargin=36,
        topMargin=36,
        bottomMargin=36
    )

    styles = getSampleStyleSheet()
    
    # Custom palette
    c_primary = colors.HexColor("#1e3a8a")     # Deep Navy
    c_secondary = colors.HexColor("#7c3aed")   # M2 Purple
    c_accent = colors.HexColor("#0284c7")      # Bright Blue
    c_dark = colors.HexColor("#1f2937")        # Dark slate body
    c_light_bg = colors.HexColor("#f8fafc")    # Light box bg
    c_border = colors.HexColor("#e2e8f0")      # Table border
    c_green = colors.HexColor("#16a34a")       # Success green

    title_style = ParagraphStyle(
        'DocTitle',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=16,
        leading=19,
        textColor=c_primary,
        spaceAfter=2
    )

    subtitle_style = ParagraphStyle(
        'DocSubtitle',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=9.5,
        leading=12,
        textColor=c_secondary,
        spaceAfter=6
    )

    meta_style = ParagraphStyle(
        'DocMeta',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=8,
        leading=10,
        textColor=colors.HexColor("#4b5563")
    )

    h1_style = ParagraphStyle(
        'H1',
        parent=styles['Heading1'],
        fontName='Helvetica-Bold',
        fontSize=11,
        leading=14,
        textColor=c_primary,
        spaceBefore=7,
        spaceAfter=4,
        keepWithNext=True
    )

    h2_style = ParagraphStyle(
        'H2',
        parent=styles['Heading2'],
        fontName='Helvetica-Bold',
        fontSize=8.5,
        leading=11,
        textColor=c_secondary,
        spaceBefore=5,
        spaceAfter=2,
        keepWithNext=True
    )

    body_style = ParagraphStyle(
        'Body',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=8,
        leading=10.5,
        textColor=c_dark,
        spaceAfter=3
    )

    bullet_style = ParagraphStyle(
        'Bullet',
        parent=body_style,
        leftIndent=8,
        firstLineIndent=-8,
        spaceAfter=2
    )

    table_header_style = ParagraphStyle(
        'TH',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=7.5,
        leading=9.5,
        textColor=colors.white
    )

    table_cell_style = ParagraphStyle(
        'TC',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=7,
        leading=9,
        textColor=c_dark
    )

    code_style = ParagraphStyle(
        'CodeStyle',
        parent=styles['Normal'],
        fontName='Courier',
        fontSize=6.5,
        leading=8,
        textColor=colors.HexColor("#1e293b")
    )

    elements = []

    # Title & Header
    elements.append(Paragraph("WTC CAPSTONE | DATA ENGINEERING PROJECT 2024", meta_style))
    elements.append(Paragraph("Member 2: Streaming and HVS - Day 1 Standup Report", title_style))
    elements.append(Paragraph("Plan Day 1 - SETUP | Monday 23 November 2026 | Milestone: Gate 1 (Day 5)", subtitle_style))
    
    # Status Banner Box
    status_data = [
        [
            Paragraph("<b>ROLE:</b> Member 2 (Streaming & HVS)<br/><b>DATE:</b> Mon 23 Nov 2026<br/><b>BRANCH:</b> <code>M2-Day1-Set-up</code>", body_style),
            Paragraph("<b>DAY 1 DELIVERABLE STATUS:</b><br/><font color='#16a34a'><b>[PASSED] 100% COMPLETE (4/4 CHECKS)</b></font><br/>Pushed to origin remote", body_style)
        ]
    ]
    status_table = Table(status_data, colWidths=[3.5 * inch, 3.5 * inch])
    status_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), colors.HexColor("#f1f5f9")),
        ('BOX', (0, 0), (-1, -1), 1, colors.HexColor("#cbd5e1")),
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ('TOPPADDING', (0, 0), (-1, -1), 6),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
        ('LEFTPADDING', (0, 0), (-1, -1), 8),
        ('RIGHTPADDING', (0, 0), (-1, -1), 8),
    ]))
    elements.append(status_table)
    elements.append(Spacer(1, 10))

    # SECTION 1: STANDUP 3-QUESTION SYNC
    elements.append(Paragraph("1. Daily Standup Briefing (For Team Sync)", h1_style))
    
    elements.append(Paragraph("<b>Q1: What did I accomplish today? (Done)</b>", h2_style))
    elements.append(Paragraph("&bull; <b>Redpanda 3-Node Cluster:</b> Fully configured and started a 3-broker distributed streaming cluster (<code>redpanda-0</code>, <code>redpanda-1</code>, <code>redpanda-2</code>) in <code>docker-compose.yml</code> using Raft consensus. Validated cluster health (<code>Healthy: true</code>, all 3 nodes <code>[0 1 2]</code>, 0 nodes down, 0 leaderless partitions).", bullet_style))
    elements.append(Paragraph("&bull; <b>Redpanda Console (Port 18084):</b> Configured multi-broker seeds and multi-broker admin APIs for high availability. Verified Web UI accessible at <code>http://localhost:18084</code> with HTTP 200, showing all 3 brokers healthy and operational.", bullet_style))
    elements.append(Paragraph("&bull; <b>ScyllaDB High-Velocity Store:</b> Integrated ScyllaDB 5.4 in <code>docker-compose.yml</code>. Addressed <b>Risk 2</b> (Docker cannot run everything) by strictly capping CPU and memory via Seastar flags (<code>--smp 1 --memory 400M --overprovisioned 1 --developer-mode 1</code>) and Compose resource limits (<code>cpus: 1.0</code>, <code>memory: 1g</code>, reservations: <code>0.5 cpus</code>, <code>256m memory</code>).", bullet_style))
    elements.append(Paragraph("&bull; <b>ScyllaDB Verification:</b> Verified node status as <b>UN (Up Normal)</b> via <code>nodetool status</code>. Verified CQL native transport on host port 9042 via <code>cqlsh</code>. Tested keyspace creation, primary key schema definition (<code>((msisdn), start_time, category, usage_type)</code>), row upserts, and single-partition range queries.", bullet_style))
    elements.append(Paragraph("&bull; <b>Automated Verification Suite:</b> Built <code>scripts/verify_m2_setup.py</code> which automatically executes and verifies cluster health, console reachability, ScyllaDB node status, and resource capping. Result: <b>4/4 checks passed</b>.", bullet_style))
    elements.append(Paragraph("&bull; <b>Documentation & Git Protocol:</b> Documented complete setup in <code>docs/member-2-day1-setup.md</code>. Created feature branch <code>M2-Day1-Set-up</code>, committed incrementally by file name without blanket staging, and pushed to GitLab remote.", bullet_style))
    
    elements.append(Spacer(1, 4))
    elements.append(Paragraph("<b>Q2: What will I do tomorrow? (Day 2 - CONTRACTS)</b>", h2_style))
    elements.append(Paragraph("&bull; <b>Lock ScyllaDB Schema & Table:</b> Agree on and lock the table definition (keyspace, partition key <code>(msisdn)</code>, clustering keys <code>start_time, category, usage_type</code>) with Member 3 (API).", bullet_style))
    elements.append(Paragraph("&bull; <b>Lock Event Schemas:</b> Align with Member 1 on JSON schemas for <code>cdr-data-events</code>, <code>cdr-voice-events</code>, and <code>tick-data</code> topics.", bullet_style))
    elements.append(Paragraph("&bull; <b>SLA Latency Budgeting (Risk 1):</b> Establish latency budgets across SFTP poller linger, window tumble/flush, and ScyllaDB asynchronous write batching to guarantee the < 60s SLA.", bullet_style))
    elements.append(Paragraph("&bull; <b>Mock Data Producers:</b> Implement mock CDR and Forex tick producers to enable independent development of the Stream Worker (<code>D3</code>) before Gate 1.", bullet_style))

    elements.append(Spacer(1, 4))
    elements.append(Paragraph("<b>Q3: Any blockers or risks?</b>", h2_style))
    elements.append(Paragraph("&bull; <b>Blockers: None.</b> All M2 containers start cleanly, remain healthy, and expose expected ports without port conflicts.", bullet_style))
    elements.append(Paragraph("&bull; <b>Risk 2 (Docker resources): Resolved & Demonstrable.</b> ScyllaDB and Redpanda resource capping was verified under test load. System stability confirmed.", bullet_style))
    elements.append(Paragraph("&bull; <b>Risk 6 (Replay safety & duplicates):</b> Architecture confirmed on Day 1 — Stream Worker will upsert absolute window aggregates and commit offsets only after confirmed ScyllaDB persistence.", bullet_style))

    elements.append(Spacer(1, 8))

    # SECTION 2: DELIVERABLES CHECKLIST TABLE
    elements.append(Paragraph("2. Day 1 Deliverables Verification Matrix", h1_style))
    
    check_data = [
        [Paragraph("Deliverable", table_header_style), Paragraph("Requirement", table_header_style), Paragraph("Command / Evidence", table_header_style), Paragraph("Status", table_header_style)],
        [
            Paragraph("<b>Redpanda 3-Node Cluster</b>", table_cell_style),
            Paragraph("3 brokers running with Raft consensus in docker-compose", table_cell_style),
            Paragraph("<code>rpk cluster health</code><br/>Healthy: true, nodes: [0 1 2]", code_style),
            Paragraph("<font color='#16a34a'><b>PASSED</b></font>", table_cell_style)
        ],
        [
            Paragraph("<b>Redpanda Console</b>", table_cell_style),
            Paragraph("Reachable in browser; all 3 brokers shown healthy", table_cell_style),
            Paragraph("<code>curl -s http://localhost:18084/api/cluster</code><br/>HTTP 200, 3 brokers connected", code_style),
            Paragraph("<font color='#16a34a'><b>PASSED</b></font>", table_cell_style)
        ],
        [
            Paragraph("<b>ScyllaDB in Compose</b>", table_cell_style),
            Paragraph("ScyllaDB container running with CQL port open", table_cell_style),
            Paragraph("<code>nodetool status</code><br/>Status=UN (Up Normal), rack1", code_style),
            Paragraph("<font color='#16a34a'><b>PASSED</b></font>", table_cell_style)
        ],
        [
            Paragraph("<b>Resource Capping (Risk 2)</b>", table_cell_style),
            Paragraph("Cap memory & CPU in compose (Risk 2)", table_cell_style),
            Paragraph("<code>--smp 1 --memory 400M</code><br/>limits: 1 CPU, 1 GB RAM", code_style),
            Paragraph("<font color='#16a34a'><b>PASSED</b></font>", table_cell_style)
        ],
        [
            Paragraph("<b>CQL Shell & Schemas</b>", table_cell_style),
            Paragraph("CQL native transport accepting queries", table_cell_style),
            Paragraph("<code>cqlsh -e 'DESCRIBE KEYSPACES;'</code><br/>System keyspaces listed", code_style),
            Paragraph("<font color='#16a34a'><b>PASSED</b></font>", table_cell_style)
        ],
        [
            Paragraph("<b>Documentation</b>", table_cell_style),
            Paragraph("Teammate can repeat setup from clean checkout", table_cell_style),
            Paragraph("<code>docs/member-2-day1-setup.md</code><br/>Complete reproduction guide", code_style),
            Paragraph("<font color='#16a34a'><b>PASSED</b></font>", table_cell_style)
        ],
        [
            Paragraph("<b>Git Protocol</b>", table_cell_style),
            Paragraph("Feature branch, specific staging, branch pushed", table_cell_style),
            Paragraph("Branch: <code>M2-Day1-Set-up</code><br/>Pushed to origin remote", code_style),
            Paragraph("<font color='#16a34a'><b>PASSED</b></font>", table_cell_style)
        ]
    ]

    t_check = Table(check_data, colWidths=[1.5 * inch, 2.0 * inch, 2.6 * inch, 0.9 * inch])
    t_check.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), c_primary),
        ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('GRID', (0, 0), (-1, -1), 0.5, c_border),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, c_light_bg]),
        ('TOPPADDING', (0, 0), (-1, -1), 4),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
        ('LEFTPADDING', (0, 0), (-1, -1), 5),
        ('RIGHTPADDING', (0, 0), (-1, -1), 5),
    ]))
    elements.append(t_check)

    elements.append(PageBreak())

    # SECTION 3: TECHNICAL SPECIFICATIONS & PORTS
    elements.append(Paragraph("3. Technical Architecture & Published Port Reference", h1_style))
    elements.append(Paragraph("All streaming and high-velocity store ports are mapped to avoid collision with standard developer workstations:", body_style))

    port_data = [
        [Paragraph("Service", table_header_style), Paragraph("Internal", table_header_style), Paragraph("Host Port", table_header_style), Paragraph("Protocol", table_header_style), Paragraph("Purpose / Description", table_header_style)],
        [Paragraph("<code>redpanda-0</code>", table_cell_style), Paragraph("9092", table_cell_style), Paragraph("19092", table_cell_style), Paragraph("Kafka", table_cell_style), Paragraph("Broker 0 Kafka API", table_cell_style)],
        [Paragraph("<code>redpanda-0</code>", table_cell_style), Paragraph("8081", table_cell_style), Paragraph("18081", table_cell_style), Paragraph("HTTP", table_cell_style), Paragraph("Schema Registry Node 0", table_cell_style)],
        [Paragraph("<code>redpanda-0</code>", table_cell_style), Paragraph("9644", table_cell_style), Paragraph("19644", table_cell_style), Paragraph("HTTP", table_cell_style), Paragraph("Admin API Node 0", table_cell_style)],
        [Paragraph("<code>redpanda-1</code>", table_cell_style), Paragraph("9092", table_cell_style), Paragraph("29092", table_cell_style), Paragraph("Kafka", table_cell_style), Paragraph("Broker 1 Kafka API", table_cell_style)],
        [Paragraph("<code>redpanda-1</code>", table_cell_style), Paragraph("8081", table_cell_style), Paragraph("28081", table_cell_style), Paragraph("HTTP", table_cell_style), Paragraph("Schema Registry Node 1", table_cell_style)],
        [Paragraph("<code>redpanda-1</code>", table_cell_style), Paragraph("9644", table_cell_style), Paragraph("29644", table_cell_style), Paragraph("HTTP", table_cell_style), Paragraph("Admin API Node 1", table_cell_style)],
        [Paragraph("<code>redpanda-2</code>", table_cell_style), Paragraph("9092", table_cell_style), Paragraph("39092", table_cell_style), Paragraph("Kafka", table_cell_style), Paragraph("Broker 2 Kafka API", table_cell_style)],
        [Paragraph("<code>redpanda-2</code>", table_cell_style), Paragraph("8081", table_cell_style), Paragraph("38081", table_cell_style), Paragraph("HTTP", table_cell_style), Paragraph("Schema Registry Node 2", table_cell_style)],
        [Paragraph("<code>redpanda-2</code>", table_cell_style), Paragraph("9644", table_cell_style), Paragraph("39644", table_cell_style), Paragraph("HTTP", table_cell_style), Paragraph("Admin API Node 2", table_cell_style)],
        [Paragraph("<code>console</code>", table_cell_style), Paragraph("8080", table_cell_style), Paragraph("18084", table_cell_style), Paragraph("HTTP", table_cell_style), Paragraph("Redpanda Console UI & API", table_cell_style)],
        [Paragraph("<code>scylladb</code>", table_cell_style), Paragraph("9042", table_cell_style), Paragraph("9042", table_cell_style), Paragraph("CQL", table_cell_style), Paragraph("ScyllaDB Native Transport API", table_cell_style)],
    ]

    t_ports = Table(port_data, colWidths=[1.2 * inch, 0.9 * inch, 0.9 * inch, 0.9 * inch, 3.1 * inch])
    t_ports.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), c_secondary),
        ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('GRID', (0, 0), (-1, -1), 0.5, c_border),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, c_light_bg]),
        ('TOPPADDING', (0, 0), (-1, -1), 3),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 3),
        ('LEFTPADDING', (0, 0), (-1, -1), 5),
        ('RIGHTPADDING', (0, 0), (-1, -1), 5),
    ]))
    elements.append(t_ports)

    elements.append(Spacer(1, 10))

    # SECTION 4: VERIFICATION LOG OUTPUT EVIDENCE
    elements.append(Paragraph("4. Verification Command Outputs (Audit Evidence)", h1_style))
    
    elements.append(Paragraph("<b>4.1 Redpanda Cluster Health (<code>rpk cluster health</code>)</b>", h2_style))
    rp_log = """CLUSTER HEALTH OVERVIEW
Healthy:                          true
Unhealthy reasons:                []
Controller ID:                    0
All nodes:                        [0 1 2]
Nodes down:                       []
Leaderless partitions (0):        []
Under-replicated partitions (0):  []"""
    elements.append(Paragraph(rp_log.replace("\n", "<br/>").replace(" ", "&nbsp;"), code_style))

    elements.append(Spacer(1, 4))
    elements.append(Paragraph("<b>4.2 Redpanda Console Cluster API (<code>GET http://localhost:18084/api/cluster</code>)</b>", h2_style))
    console_log = """HTTP/1.1 200 OK
{
  "clusterInfo": {
    "controllerId": 0,
    "brokers": [
      {"brokerId": 0, "address": "redpanda-0"},
      {"brokerId": 1, "address": "redpanda-1"},
      {"brokerId": 2, "address": "redpanda-2"}
    ],
    "kafkaVersion": "Redpanda v24.2.7"
  }
}"""
    elements.append(Paragraph(console_log.replace("\n", "<br/>").replace(" ", "&nbsp;"), code_style))

    elements.append(Spacer(1, 4))
    elements.append(Paragraph("<b>4.3 ScyllaDB Node Status (<code>nodetool status</code>)</b>", h2_style))
    scylla_log = """Datacenter: datacenter1
Status=Up/Down | State=Normal/Leaving/Joining/Moving
--  Address    Load       Tokens  Owns  Host ID                               Rack
UN  10.89.0.7  100.26 KB  256     ?     5ac55d24-38f0-4cd8-b3e2-5612b26d1cfd  rack1"""
    elements.append(Paragraph(scylla_log.replace("\n", "<br/>").replace(" ", "&nbsp;"), code_style))

    elements.append(Spacer(1, 8))

    # SECTION 5: GIT COMMITS & BRANCH AUDIT
    elements.append(Paragraph("5. Git Audit & Commit History", h1_style))
    elements.append(Paragraph("In accordance with the Capstone Git Safety Rules (no blanket staging, incremental commits, feature branch pushes):", body_style))

    git_data = [
        [Paragraph("Commit Hash", table_header_style), Paragraph("Commit Message", table_header_style), Paragraph("Files Changed", table_header_style)],
        [
            Paragraph("<code>d152bde</code>", code_style),
            Paragraph("D1: add ScyllaDB and configure 3-broker Redpanda Console in docker-compose", table_cell_style),
            Paragraph("<code>docker-compose.yml</code>", code_style)
        ],
        [
            Paragraph("<code>c755cee</code>", code_style),
            Paragraph("D1: add comprehensive Day 1 setup documentation for Member 2", table_cell_style),
            Paragraph("<code>docs/member-2-day1-setup.md</code>", code_style)
        ],
        [
            Paragraph("<code>cf5ac89</code>", code_style),
            Paragraph("D1: add automated verification script for Member 2 Day 1 deliverables", table_cell_style),
            Paragraph("<code>scripts/verify_m2_setup.py</code>", code_style)
        ],
        [
            Paragraph("<code>83ac22d</code>", code_style),
            Paragraph("D1: add PDF standup report generator script", table_cell_style),
            Paragraph("<code>scripts/generate_standup_pdf.py</code>", code_style)
        ]
    ]

    t_git = Table(git_data, colWidths=[1.1 * inch, 4.2 * inch, 1.7 * inch])
    t_git.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), c_primary),
        ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('GRID', (0, 0), (-1, -1), 0.5, c_border),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, c_light_bg]),
        ('TOPPADDING', (0, 0), (-1, -1), 3),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 3),
        ('LEFTPADDING', (0, 0), (-1, -1), 5),
        ('RIGHTPADDING', (0, 0), (-1, -1), 5),
    ]))
    elements.append(t_git)

    elements.append(Spacer(1, 10))
    elements.append(HRFlowable(width="100%", thickness=0.5, color=colors.HexColor("#cbd5e1"), spaceBefore=5, spaceAfter=5))
    elements.append(Paragraph("<b>End-of-Day Sign-Off:</b> Member 2 Day 1 checklist is 100% complete, verified, and branch <code>M2-Day1-Set-up</code> is pushed to remote origin.", body_style))

    doc.build(elements, canvasmaker=NumberedCanvas)
    print(f"PDF generated successfully: {filename}")


if __name__ == "__main__":
    out_dir = os.path.dirname(os.path.abspath(__file__))
    project_root = os.path.abspath(os.path.join(out_dir, ".."))
    
    pdf_path_docs = os.path.join(project_root, "docs", "member-2-day1-standup-report.pdf")
    pdf_path_root = os.path.join(project_root, "member-2-day1-standup-report.pdf")
    
    os.makedirs(os.path.join(project_root, "docs"), exist_ok=True)
    build_pdf(pdf_path_docs)
    build_pdf(pdf_path_root)
