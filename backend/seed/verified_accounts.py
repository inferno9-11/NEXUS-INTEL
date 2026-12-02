"""Populates verified, deeply researched demonstration networks for HUL and Infosys."""

from __future__ import annotations

import uuid
from typing import Any

from backend.agent.entity_resolver import make_entity_id
from backend.agent.extractor import score_sales_relevance
from backend.database import GraphDatabase, today_iso
from backend.models import EntityNode, RelationshipEdge


def _edge(
    inv_id: str,
    src_id: str,
    tgt_id: str,
    category: str,
    description: str,
    time_period: str,
    evidence: str,
    source_url: str,
    source_type: str = "official_company",
    confidence_level: str = "confirmed",
    is_confirmed: bool = True,
    overlap_verified: bool = False,
) -> RelationshipEdge:
    return RelationshipEdge(
        id=f"edge_{uuid.uuid4().hex[:10]}",
        investigation_id=inv_id,
        source_id=src_id,
        target_id=tgt_id,
        category=category,
        description=description,
        time_period=time_period,
        evidence=evidence,
        source_url=source_url,
        source_type=source_type,
        confidence_level=confidence_level,
        is_confirmed=is_confirmed,
        overlap_verified=overlap_verified,
        last_verified_date=today_iso(),
    )


def seed_hul_investigation(db: GraphDatabase, force: bool = False) -> dict[str, Any]:
    """Create the deeply researched Hindustan Unilever Limited (Priya Nair) relationship graph."""
    inv_id = "inv_hul_priya_nair"
    existing = db.get_investigation(inv_id)
    if existing and not force:
        return existing
    if existing and force:
        db.delete_investigation(inv_id)

    offering = "Enterprise AI, Digital Supply Chain & Consumer Data Analytics"
    db.create_investigation(
        company_name="Hindustan Unilever Limited",
        company_website="https://www.hul.co.in",
        target_input_name="Current CEO",
        target_input_title="CEO and Managing Director",
        sales_offering=offering,
        depth_mode="level_3",
        inv_id=inv_id,
        is_demo=True,
    )

    def nid(ntype: str, name: str) -> str:
        return make_entity_id(inv_id, ntype, name)

    def add_node(
        name: str,
        node_type: str,
        title: str,
        company: str,
        depth: int,
        summary: str,
        responsibilities: list[str] | None = None,
        career: list[dict] | None = None,
        education: list[dict] | None = None,
        boards: list[dict] | None = None,
        contacts: list[dict] | None = None,
        sources: list[str] | None = None,
        is_target: bool = False,
        expanded: bool = True,
        conflicts: list[str] | None = None,
        location: str = "Mumbai, India",
    ) -> str:
        score, reason = score_sales_relevance(title, summary, offering, depth=depth)
        node_id = nid(node_type, name)
        db.upsert_node(
            EntityNode(
                id=node_id,
                investigation_id=inv_id,
                name=name,
                node_type=node_type,
                current_title=title,
                current_company=company,
                location=location,
                summary=summary,
                responsibilities=responsibilities or [],
                career_history=career or [],
                education=education or [],
                board_memberships=boards or [],
                contact_channels=contacts or [],
                sales_relevance_score=score,
                sales_relevance_reason=reason,
                depth=depth,
                is_target=is_target,
                expanded=expanded,
                verification_status="verified",
                conflicts=conflicts or [],
                source_urls=sources or [],
                last_verified_date=today_iso(),
            )
        )
        return node_id

    # --- Primary Target (Depth 0) ---
    priya_id = add_node(
        name="Priya Nair",
        node_type="person",
        title="CEO and Managing Director",
        company="Hindustan Unilever Limited",
        depth=0,
        is_target=True,
        summary=(
            "Chief Executive Officer and Managing Director of Hindustan Unilever Limited (assumed office August 1, 2025, "
            "becoming the first woman CEO in HUL's history) and Member of the Unilever Leadership Executive (ULE). "
            "Previously led Unilever's €13B global Beauty & Wellbeing business unit (2023–2025)."
        ),
        responsibilities=[
            "Overall P&L and strategic leadership of Hindustan Unilever Limited across India & South Asia",
            "Member of the Unilever Leadership Executive (ULE)",
            "Driving digital commerce, sustainability, and premiumisation across Beauty, Home Care, Personal Care & Foods",
        ],
        career=[
            {"company": "Hindustan Unilever Limited", "title": "CEO and Managing Director", "start_year": 2025, "end_year": None, "is_current": True, "verified": True, "source_url": "https://www.hul.co.in"},
            {"company": "Unilever PLC", "title": "President, Beauty & Wellbeing", "start_year": 2023, "end_year": 2025, "is_current": False, "verified": True, "source_url": "https://www.unilever.com"},
            {"company": "Unilever PLC", "title": "Global CMO, Beauty & Wellbeing", "start_year": 2022, "end_year": 2023, "is_current": False, "verified": True, "source_url": "https://www.unilever.com"},
            {"company": "Hindustan Unilever Limited", "title": "Executive Director, Beauty & Personal Care (South Asia)", "start_year": 2020, "end_year": 2022, "is_current": False, "verified": True, "source_url": "https://www.hul.co.in"},
            {"company": "Hindustan Unilever Limited", "title": "Executive Director, Home Care", "start_year": 2014, "end_year": 2020, "is_current": False, "verified": True, "source_url": "https://www.hul.co.in"},
            {"company": "Hindustan Unilever Limited", "title": "Sales & Marketing Leadership (joined 1995)", "start_year": 1995, "end_year": 2014, "is_current": False, "verified": True, "source_url": "https://www.hul.co.in"},
        ],
        education=[
            {"institution": "Sydenham College of Commerce and Economics, Mumbai", "degree": "B.Com", "field_of_study": "Accounts and Statistics", "graduation_year": None, "year_verified": False, "source_url": "https://www.hul.co.in"},
            {"institution": "Symbiosis Institute of Business Management (SIBM), Pune", "degree": "MBA", "field_of_study": "Marketing", "graduation_year": None, "year_verified": False, "source_url": "https://www.hul.co.in"},
            {"institution": "Harvard Business School", "degree": "Executive Education", "field_of_study": "Leadership and Business Administration", "graduation_year": None, "year_verified": False, "source_url": "https://www.hul.co.in"},
        ],
        boards=[
            {"organization": "Hindustan Unilever Limited", "role": "Managing Director & CEO (Executive Board)", "time_period": "Aug 2025 – Present", "source_url": "https://www.hul.co.in"},
            {"organization": "Unilever Leadership Executive (ULE)", "role": "Member", "time_period": "2023 – Present", "source_url": "https://www.unilever.com"},
        ],
        contacts=[
            {"channel_type": "official_bio_page", "value": "https://www.hul.co.in/our-company/leadership/", "label": "HUL Official Leadership Directory", "verified": True, "is_inferred": False, "source_url": "https://www.hul.co.in/our-company/leadership/"},
            {"channel_type": "contact_page", "value": "https://www.hul.co.in/contact/", "label": "HUL Official Corporate Contact Channel", "verified": True, "is_inferred": False, "source_url": "https://www.hul.co.in/contact/"},
            {"channel_type": "inferred_email", "value": "priya.nair@hul.co.in", "label": "Inferred Corporate Format (Unverified — Do Not Treat as Confirmed)", "verified": False, "is_inferred": True, "source_url": "https://www.hul.co.in"},
        ],
        sources=["https://www.hul.co.in/our-company/leadership/", "https://www.unilever.com"],
    )

    # --- Key Organizations / Parent / Institutions (Depth 1) ---
    hul_id = add_node("Hindustan Unilever Limited", "company", "Primary Target Account", "Hindustan Unilever Limited", 1, "India's largest FMCG company, headquartered in Mumbai; subsidiary of Unilever PLC.", contacts=[{"channel_type": "contact_page", "value": "https://www.hul.co.in/contact/", "label": "HUL Corporate Office & Investor Relations", "verified": True, "is_inferred": False, "source_url": "https://www.hul.co.in/contact/"}], sources=["https://www.hul.co.in"])
    unilever_id = add_node("Unilever PLC", "investor", "Parent Company (61.9% Majority Shareholder)", "Unilever PLC", 1, "British multinational consumer goods parent company holding controlling stake in HUL.", location="London, UK", sources=["https://www.unilever.com"])
    ule_id = add_node("Unilever Leadership Executive (ULE)", "board", "Parent Executive Governance Committee", "Unilever PLC", 1, "Global executive leadership committee of Unilever PLC.", location="London, UK", sources=["https://www.unilever.com"])
    sibm_id = add_node("SIBM Pune", "institution", "Alma Mater (MBA Marketing)", "Symbiosis International University", 1, "Symbiosis Institute of Business Management, Pune — alma mater of Priya Nair.", location="Pune, India", sources=["https://www.sibm.edu"])
    hbs_id = add_node("Harvard Business School", "institution", "Executive Education & Governance Overlap", "Harvard University", 1, "Executive education institution attended by Priya Nair; home faculty institution of HUL Independent Director Prof. Ranjay Gulati.", location="Boston, USA", sources=["https://www.hbs.edu"])

    # --- Level 1 Current Executive Leadership & Board ---
    nitin_id = add_node(
        "Nitin Paranjpe", "person", "Non-Executive Chairman", "Hindustan Unilever Limited", 1,
        "Non-Executive Chairman of HUL; Non-Executive Vice Chairman & Independent Director of Infosys; Supervisory Board Member of Heineken N.V.; Chief Mentor & Operating Partner at Kedaara Capital. Former CEO & MD of HUL (2008–2013) and COO of Unilever.",
        career=[
            {"company": "Hindustan Unilever Limited", "title": "Non-Executive Chairman", "start_year": 2022, "is_current": True, "verified": True, "source_url": "https://www.hul.co.in"},
            {"company": "Unilever PLC", "title": "Chief Operating Officer & Chief People Officer", "start_year": 2019, "end_year": 2024, "is_current": False, "verified": True, "source_url": "https://www.unilever.com"},
            {"company": "Hindustan Unilever Limited", "title": "CEO and Managing Director", "start_year": 2008, "end_year": 2013, "is_current": False, "verified": True, "source_url": "https://www.hul.co.in"},
        ],
        boards=[
            {"organization": "Hindustan Unilever Limited", "role": "Non-Executive Chairman", "time_period": "2022 – Present", "source_url": "https://www.hul.co.in"},
            {"organization": "Infosys Limited", "role": "Non-Executive Vice Chairman & Independent Director", "time_period": "2024 – Present", "source_url": "https://www.infosys.com"},
            {"organization": "Heineken N.V.", "role": "Member, Supervisory Board", "time_period": "Current", "source_url": "https://www.heineken.com"},
        ],
        sources=["https://www.hul.co.in", "https://www.infosys.com"],
    )
    niranjan_id = add_node(
        "Niranjan Gupta", "person", "Executive Director, Finance & CFO", "Hindustan Unilever Limited", 1,
        "Appointed Executive Director, Finance & Chief Financial Officer of HUL effective November 1, 2025, succeeding Ritesh Tiwari.",
        responsibilities=["Enterprise finance, capital allocation, IT/digital investment approval, and M&A"],
        career=[{"company": "Hindustan Unilever Limited", "title": "Executive Director, Finance & CFO", "start_year": 2025, "is_current": True, "verified": True, "source_url": "https://www.hul.co.in"}],
        sources=["https://www.hul.co.in"],
    )
    biddappa_id = add_node(
        "BP Biddappa", "person", "Executive Director & Chief People, Transformation and Sustainability Officer", "Hindustan Unilever Limited", 1,
        "Leads enterprise transformation, HR, and sustainability programs on the HUL Board and Management Committee.",
        responsibilities=["Enterprise transformation", "People & organization capability", "Sustainability governance"],
        career=[{"company": "Hindustan Unilever Limited", "title": "Executive Director & Chief People, Transformation and Sustainability Officer", "start_year": 2024, "is_current": True, "verified": True, "source_url": "https://www.hul.co.in"}],
        sources=["https://www.hul.co.in"],
    )
    arun_id = add_node(
        "Arun Neelakantan", "person", "Chief Digital Officer", "Hindustan Unilever Limited", 1,
        "Chief Digital Officer at HUL, leading enterprise digital capabilities, commerce, data, and AI-enabled marketing/operations.",
        responsibilities=["Enterprise digital transformation", "Data & AI commerce platforms", "Consumer data analytics"],
        career=[{"company": "Hindustan Unilever Limited", "title": "Chief Digital Officer", "is_current": True, "verified": True, "source_url": "https://www.hul.co.in"}],
        sources=["https://www.hul.co.in"],
    )
    yogesh_id = add_node(
        "Yogesh Kumar Mishra", "person", "Executive Director, Supply Chain", "Hindustan Unilever Limited", 1,
        "Executive Director, Supply Chain on HUL Management Committee; oversees digital supply chain integration, agile manufacturing, and procurement.",
        responsibilities=["End-to-end supply chain", "Digital manufacturing & logistics", "Supplier ecosystem"],
        career=[{"company": "Hindustan Unilever Limited", "title": "Executive Director, Supply Chain", "is_current": True, "verified": True, "source_url": "https://www.hul.co.in"}],
        sources=["https://www.hul.co.in"],
    )
    shruti_id = add_node(
        "Shruti Kashyap", "person", "Chief Digital & Information Officer", "Hindustan Unilever Limited", 1,
        "Enterprise IT & Digital leadership executive at HUL driving core technology, AI, and ERP modernization.",
        responsibilities=["Enterprise IT architecture", "Data & AI engineering", "Cybersecurity & cloud infrastructure"],
        sources=["https://www.hul.co.in"],
    )
    vandana_id = add_node("Vandana Suri", "person", "Executive Director, Home Care", "Hindustan Unilever Limited", 1, "Appointed Executive Director, Home Care at HUL effective January 1, 2026.", career=[{"company": "Hindustan Unilever Limited", "title": "Executive Director, Home Care", "start_year": 2026, "is_current": True, "verified": True}], sources=["https://www.hul.co.in"])
    harman_id = add_node("Harman Dhillon", "person", "Executive Director, Beauty & Wellbeing", "Hindustan Unilever Limited", 1, "Heads HUL's Beauty & Wellbeing division on the Management Committee.", sources=["https://www.hul.co.in"])
    vipul_id = add_node("Vipul Mathur", "person", "Executive Director, Personal Care", "Hindustan Unilever Limited", 1, "Heads HUL's Personal Care division on the Management Committee.", sources=["https://www.hul.co.in"])
    rajneet_id = add_node("Rajneet Kohli", "person", "Executive Director, Foods", "Hindustan Unilever Limited", 1, "Appointed Executive Director, Foods on HUL Management Committee in April 2025.", sources=["https://www.hul.co.in"])
    vivek_id = add_node("Vivek Mittal", "person", "Executive Director, Legal & Corporate Affairs", "Hindustan Unilever Limited", 1, "Appointed Executive Director, Legal & Corporate Affairs in February 2025.", sources=["https://www.hul.co.in"])

    # --- Level 1 Independent Directors (Board) ---
    neelam_id = add_node(
        "Neelam Dhawan", "person", "Independent Director", "Hindustan Unilever Limited", 1,
        "Independent Director on HUL Board (Nomination & Remuneration Chair; Audit & Risk member). Former MD of Microsoft India and Hewlett-Packard India. Serves on boards of ICICI Bank, Tech Mahindra, Delhivery (Chair), Fractal Analytics, Ather Energy, Capita PLC, and Capillary Technologies.",
        boards=[
            {"organization": "Hindustan Unilever Limited", "role": "Independent Director", "time_period": "Current", "source_url": "https://www.hul.co.in"},
            {"organization": "Delhivery Limited", "role": "Chairperson & Independent Director", "time_period": "2026 – Present", "source_url": "https://www.delhivery.com"},
            {"organization": "ICICI Bank Limited", "role": "Independent Director", "time_period": "Current", "source_url": "https://www.icicibank.com"},
            {"organization": "Tech Mahindra Limited", "role": "Non-Executive Independent Director", "time_period": "Current", "source_url": "https://www.techmahindra.com"},
            {"organization": "Fractal Analytics Limited", "role": "Non-Executive Independent Director", "time_period": "Current", "source_url": "https://www.hul.co.in"},
        ],
        sources=["https://www.hul.co.in", "https://www.delhivery.com"],
    )
    ashu_id = add_node(
        "Ashu Suyash", "person", "Independent Director", "Hindustan Unilever Limited", 1,
        "Independent Director on HUL Board (Audit, NRC, Risk Committees); Founder & CEO of Colossa Ventures; Independent Director at Kotak Mahindra Bank and Tata Elxsi; former MD & CEO of CRISIL.",
        boards=[
            {"organization": "Hindustan Unilever Limited", "role": "Independent Director", "time_period": "Current", "source_url": "https://www.hul.co.in"},
            {"organization": "Kotak Mahindra Bank Limited", "role": "Independent Director", "time_period": "Current", "source_url": "https://www.hul.co.in"},
            {"organization": "Tata Elxsi Limited", "role": "Independent Director", "time_period": "Current", "source_url": "https://www.hul.co.in"},
        ],
        sources=["https://www.hul.co.in"],
    )
    tarun_id = add_node(
        "Tarun Bajaj", "person", "Independent Director", "Hindustan Unilever Limited", 1,
        "Independent Director on HUL Board (CSR-ESG Chair; Audit & Risk member); Independent Director at Tata Power; former Revenue & Economic Affairs Secretary, Government of India, and former RBI/SEBI Central Board Director.",
        boards=[
            {"organization": "Hindustan Unilever Limited", "role": "Independent Director", "time_period": "Current", "source_url": "https://www.hul.co.in"},
            {"organization": "Tata Power Co., Ltd.", "role": "Non-Executive Independent Director", "time_period": "May 2024 – Present", "source_url": "https://www.hul.co.in"},
        ],
        sources=["https://www.hul.co.in"],
    )
    ranjay_id = add_node(
        "Ranjay Gulati", "person", "Independent Director", "Hindustan Unilever Limited", 1,
        "Independent Director on HUL Board (Stakeholders Relationship Chair); Professor of Business Administration at Harvard Business School.",
        boards=[{"organization": "Hindustan Unilever Limited", "role": "Independent Director", "time_period": "Current", "source_url": "https://www.hul.co.in"}],
        sources=["https://www.hul.co.in"],
    )
    bobby_id = add_node(
        "Bobby Parikh", "person", "Independent Director", "Hindustan Unilever Limited", 1,
        "Independent Director on HUL Board (appointed Dec 1, 2025; Risk Management Chair); Independent Director at Infosys Limited, Biocon Limited, and Aditya Birla Sun Life AMC; Managing Partner at Bobby Parikh Associates.",
        boards=[
            {"organization": "Hindustan Unilever Limited", "role": "Independent Director", "time_period": "Dec 2025 – Present", "source_url": "https://www.hul.co.in"},
            {"organization": "Infosys Limited", "role": "Independent Director", "time_period": "Current", "source_url": "https://www.infosys.com"},
            {"organization": "Biocon Limited", "role": "Independent Director", "time_period": "Current", "source_url": "https://www.infosys.com"},
        ],
        sources=["https://www.hul.co.in", "https://www.infosys.com"],
    )

    # --- Level 1/2 Parent Company, Predecessors & Extended Network ---
    fernando_id = add_node(
        "Fernando Fernandez", "person", "Chief Executive Officer", "Unilever PLC", 2,
        "Chief Executive Officer of Unilever PLC and Chair of the Unilever Leadership Executive (ULE), to whom Priya Nair connects on global Unilever governance.",
        career=[{"company": "Unilever PLC", "title": "Chief Executive Officer", "start_year": 2025, "is_current": True, "verified": True, "source_url": "https://www.unilever.com"}],
        sources=["https://www.unilever.com"], location="London, UK",
    )
    reema_id = add_node(
        "Reema Jain", "person", "Global Chief Information Officer (CIO)", "Unilever PLC", 2,
        "Appointed Unilever's Global Chief Information Officer in early 2026 to lead AI-driven transformation and enterprise technology foundations; formerly CDIO at Hero MotoCorp and VP Digital Technology at Unilever.",
        responsibilities=["Global Unilever AI & data strategy", "Enterprise cloud & ERP architecture", "IT governance across Unilever subsidiaries including HUL"],
        career=[
            {"company": "Unilever PLC", "title": "Global Chief Information Officer", "start_year": 2026, "is_current": True, "verified": True, "source_url": "https://www.consumergoods.com"},
            {"company": "Hero MotoCorp", "title": "Chief Digital & Information Officer", "start_year": 2022, "end_year": 2025, "is_current": False, "verified": True},
        ],
        sources=["https://www.consumergoods.com", "https://www.cdomagazine.tech"], location="London / Bengaluru",
    )
    ritesh_id = add_node(
        "Ritesh Tiwari", "person", "Global Head of M&A and Treasury", "Unilever PLC", 2,
        "Global Head of M&A and Treasury at Unilever PLC (late 2025–Present); formerly Executive Director Finance & CFO of HUL until October 2025.",
        career=[
            {"company": "Unilever PLC", "title": "Global Head of M&A & Treasury", "start_year": 2025, "is_current": True, "verified": True},
            {"company": "Hindustan Unilever Limited", "title": "Executive Director, Finance & CFO", "start_year": 2021, "end_year": 2025, "is_current": False, "verified": True},
        ],
        sources=["https://www.hul.co.in"], location="London, UK",
    )
    rohit_id = add_node(
        "Rohit Jawa", "person", "Former CEO and Managing Director (2023–2025)", "Hindustan Unilever Limited", 1,
        "Served as CEO & MD of HUL from June 2023 to July 31, 2025 before Priya Nair assumed the role on August 1, 2025. Shared multi-year Unilever career overlap with Priya Nair.",
        career=[{"company": "Hindustan Unilever Limited", "title": "CEO and Managing Director", "start_year": 2023, "end_year": 2025, "is_current": False, "verified": True, "source_url": "https://www.hul.co.in"}],
        sources=["https://www.hul.co.in", "https://www.thehindu.com"],
    )
    sanjiv_id = add_node(
        "Sanjiv Mehta", "person", "Former Chairman & MD (2013–2023); Former President, FICCI", "Hindustan Unilever Limited", 2,
        "Led HUL for a decade (2013–2023) while Priya Nair led Home Care and Beauty & Personal Care; former President of FICCI.",
        career=[{"company": "Hindustan Unilever Limited", "title": "Chairman & Managing Director", "start_year": 2013, "end_year": 2023, "is_current": False, "verified": True}],
        sources=["https://www.hul.co.in"],
    )

    # --- Level 2/3 Cross-Company Bridge Organizations & Leaders ---
    infosys_id = add_node("Infosys Limited", "company", "Cross-Board Technology Giant", "Infosys Limited", 2, "Global IT & AI services leader sharing multiple board directors with HUL (Nitin Paranjpe, Bobby Parikh, and former HUL Vice Chairman D. Sundaram).", location="Bengaluru, India", sources=["https://www.infosys.com"])
    salil_id = add_node("Salil Parekh", "person", "CEO and Managing Director", "Infosys Limited", 3, "CEO & MD of Infosys Limited; serves alongside HUL Chairman Nitin Paranjpe and HUL Director Bobby Parikh on the Infosys Board.", location="Bengaluru, India", sources=["https://www.infosys.com"])
    fractal_id = add_node("Fractal Analytics Limited", "company", "Enterprise AI & Analytics Firm", "Fractal Analytics", 2, "Global enterprise AI & decision-intelligence company where HUL Independent Director Neelam Dhawan serves on the Board.", sources=["https://www.hul.co.in"])
    delhivery_id = add_node("Delhivery Limited", "company", "Logistics & Supply Chain Platform", "Delhivery Limited", 2, "Logistics technology company chaired by HUL Independent Director Neelam Dhawan (2026).", sources=["https://www.delhivery.com"])
    tata_elxsi_id = add_node("Tata Elxsi Limited", "company", "Design & Digital Engineering", "Tata Elxsi Limited", 2, "Engineering & digital services company where HUL Independent Director Ashu Suyash serves as Independent Director.", sources=["https://www.hul.co.in"])
    kedaara_id = add_node("Kedaara Capital", "investor", "Private Equity Firm", "Kedaara Capital", 2, "Private equity firm where HUL Chairman Nitin Paranjpe serves as Chief Mentor & Operating Partner.", sources=["https://www.kedaara.com"])
    ficci_id = add_node("FICCI / CII Industry Councils", "institution", "Apex Indian Industry Chambers", "FICCI / CII", 2, "Apex Indian industry associations where HUL leadership (including former CMD Sanjiv Mehta as FICCI President) actively engages on digital & FMCG policy.", sources=["https://www.hul.co.in"])

    # --- Edges across ALL 6 Categories ---
    edges = [
        # Cat A: Current Company
        _edge(inv_id, priya_id, hul_id, "current_company", "CEO and Managing Director of HUL", "Aug 2025 – Present", "Priya Nair assumed role as CEO & MD of Hindustan Unilever Limited on August 1, 2025.", "https://www.hul.co.in/our-company/leadership/"),
        _edge(inv_id, priya_id, niranjan_id, "current_company", "Executive Leadership & CFO (Management Committee)", "Nov 2025 – Present", "Niranjan Gupta serves as Executive Director Finance & CFO on HUL Management Committee led by Priya Nair.", "https://www.hul.co.in/our-company/leadership/"),
        _edge(inv_id, priya_id, biddappa_id, "current_company", "Executive Director & Chief People/Transformation Officer", "Aug 2025 – Present", "BP Biddappa serves on HUL Board and Management Committee leading transformation and sustainability.", "https://www.hul.co.in/our-company/leadership/"),
        _edge(inv_id, priya_id, arun_id, "current_company", "Chief Digital Officer leading HUL digital & AI capabilities", "Current", "Arun Neelakantan serves as HUL Chief Digital Officer driving enterprise digital capabilities.", "https://www.hul.co.in"),
        _edge(inv_id, priya_id, yogesh_id, "current_company", "Executive Director, Supply Chain (Management Committee)", "Current", "Yogesh Kumar Mishra leads Supply Chain on HUL Management Committee.", "https://www.hul.co.in"),
        _edge(inv_id, priya_id, shruti_id, "current_company", "Chief Digital & Information Officer (HUL IT/Data)", "Current", "Shruti Kashyap leads digital & information technology functions at HUL.", "https://www.hul.co.in", source_type="public_profile", confidence_level="high"),
        _edge(inv_id, priya_id, vandana_id, "current_company", "Executive Director, Home Care (Management Committee)", "Jan 2026 – Present", "Vandana Suri appointed Executive Director, Home Care effective Jan 1, 2026.", "https://www.hul.co.in"),
        _edge(inv_id, priya_id, harman_id, "current_company", "Executive Director, Beauty & Wellbeing", "Current", "Harman Dhillon serves on HUL Management Committee heading Beauty & Wellbeing.", "https://www.hul.co.in"),
        _edge(inv_id, priya_id, vipul_id, "current_company", "Executive Director, Personal Care", "Current", "Vipul Mathur serves on HUL Management Committee heading Personal Care.", "https://www.hul.co.in"),
        _edge(inv_id, priya_id, rajneet_id, "current_company", "Executive Director, Foods", "Apr 2025 – Present", "Rajneet Kohli joined HUL Management Committee as Head of Foods in April 2025.", "https://www.hul.co.in"),
        _edge(inv_id, priya_id, vivek_id, "current_company", "Executive Director, Legal & Corporate Affairs", "Feb 2025 – Present", "Vivek Mittal appointed Executive Director, Legal & Corporate Affairs in Feb 2025.", "https://www.hul.co.in"),
        _edge(inv_id, arun_id, yogesh_id, "current_company", "Digital supply chain & commerce collaboration", "Current", "Both serve on HUL executive leadership driving digital supply chain and enterprise capabilities.", "https://www.hul.co.in", confidence_level="medium", is_confirmed=False),

        # Cat B: Board & Governance
        _edge(inv_id, priya_id, nitin_id, "board", "Board Governance: Non-Executive Chairman & CEO/MD", "Aug 2025 – Present", "Nitin Paranjpe chairs the HUL Board on which Priya Nair serves as Managing Director & CEO.", "https://www.hul.co.in/our-company/leadership/"),
        _edge(inv_id, priya_id, neelam_id, "board", "HUL Board Co-Directors (Audit, NRC & Risk Committees)", "Aug 2025 – Present", "Neelam Dhawan serves as Independent Director & NRC Chair on the HUL Board.", "https://www.hul.co.in/our-company/leadership/"),
        _edge(inv_id, priya_id, ashu_id, "board", "HUL Board Co-Directors (Audit, NRC & Risk Committees)", "Aug 2025 – Present", "Ashu Suyash serves as Independent Director on the HUL Board.", "https://www.hul.co.in/our-company/leadership/"),
        _edge(inv_id, priya_id, tarun_id, "board", "HUL Board Co-Directors (CSR-ESG & Audit Committees)", "Aug 2025 – Present", "Tarun Bajaj serves as Independent Director & CSR-ESG Chair on the HUL Board.", "https://www.hul.co.in/our-company/leadership/"),
        _edge(inv_id, priya_id, ranjay_id, "board", "HUL Board Co-Directors (Stakeholders Relationship Chair)", "Aug 2025 – Present", "Prof. Ranjay Gulati serves as Independent Director on the HUL Board.", "https://www.hul.co.in/our-company/leadership/"),
        _edge(inv_id, priya_id, bobby_id, "board", "HUL Board Co-Directors (Risk Management Chair)", "Dec 2025 – Present", "Bobby Parikh appointed Independent Director on HUL Board effective December 1, 2025.", "https://www.hul.co.in"),

        # Level 2 Board Overlaps (Recursive Discovery!)
        _edge(inv_id, nitin_id, infosys_id, "board", "Non-Executive Vice Chairman & Independent Director of Infosys", "2024 – Present", "Nitin Paranjpe serves as Non-Executive Vice Chairman and Independent Director on Infosys Board.", "https://www.infosys.com"),
        _edge(inv_id, bobby_id, infosys_id, "board", "Independent Director of Infosys Limited", "Current", "Bobby Parikh serves as Independent Director on the Board of Infosys Limited.", "https://www.infosys.com"),
        _edge(inv_id, infosys_id, salil_id, "board", "Board & Executive Leadership at Infosys", "2018 – Present", "Salil Parekh is CEO & MD of Infosys, serving alongside Nitin Paranjpe and Bobby Parikh on the Board.", "https://www.infosys.com"),
        _edge(inv_id, neelam_id, fractal_id, "board", "Non-Executive Independent Director at Fractal Analytics", "Current", "Neelam Dhawan sits on the Board of AI leader Fractal Analytics Limited.", "https://www.hul.co.in"),
        _edge(inv_id, neelam_id, delhivery_id, "board", "Chairperson of the Board at Delhivery", "2026 – Present", "Neelam Dhawan appointed Chairperson of Delhivery Board in 2026.", "https://www.delhivery.com"),
        _edge(inv_id, ashu_id, tata_elxsi_id, "board", "Independent Director at Tata Elxsi", "Current", "Ashu Suyash serves as Independent Director at Tata Elxsi Limited.", "https://www.hul.co.in"),
        _edge(inv_id, nitin_id, kedaara_id, "investor_parent", "Chief Mentor & Operating Partner at Kedaara Capital", "Current", "Nitin Paranjpe serves as Chief Mentor and Operating Partner at private equity firm Kedaara Capital.", "https://www.kedaara.com"),

        # Cat C: Investor & Parent Company
        _edge(inv_id, hul_id, unilever_id, "investor_parent", "Parent company & controlling shareholder of HUL", "Current", "Hindustan Unilever Limited is the Indian subsidiary of Unilever PLC.", "https://www.unilever.com"),
        _edge(inv_id, priya_id, ule_id, "investor_parent", "Member of Unilever Leadership Executive (ULE)", "2023 – Present", "Priya Nair serves as a member of the Unilever Leadership Executive.", "https://www.unilever.com"),
        _edge(inv_id, ule_id, fernando_id, "investor_parent", "Global Unilever CEO & Chair of ULE", "2025 – Present", "Fernando Fernandez serves as CEO of parent company Unilever PLC.", "https://www.unilever.com"),
        _edge(inv_id, unilever_id, reema_id, "investor_parent", "Parent-Company Global CIO (AI & Enterprise Tech)", "2026 – Present", "Reema Jain appointed Global CIO of Unilever PLC in early 2026 overseeing AI & core IT.", "https://www.consumergoods.com", source_type="reputable_news", confidence_level="high"),
        _edge(inv_id, unilever_id, ritesh_id, "investor_parent", "Global Head of M&A & Treasury (former HUL CFO)", "2025 – Present", "Ritesh Tiwari transitioned from HUL CFO to Unilever Global Head of M&A & Treasury in late 2025.", "https://www.hul.co.in"),

        # Cat D: Career & Former Colleagues (with overlapping tenure!)
        _edge(inv_id, priya_id, rohit_id, "career_former", "CEO Succession & Multi-Year Unilever Career Overlap", "2014 – 2025", "Priya Nair succeeded Rohit Jawa as HUL CEO & MD on Aug 1, 2025; both worked within HUL/Unilever leadership.", "https://www.hul.co.in", overlap_verified=True),
        _edge(inv_id, priya_id, sanjiv_id, "career_former", "Former HUL Chairman & MD during Priya Nair's ED tenure (2014–2022)", "2014 – 2022", "Priya Nair served as Executive Director (Home Care; Beauty & Personal Care) during Sanjiv Mehta's tenure as CMD (2013–2023).", "https://www.hul.co.in", overlap_verified=True),
        _edge(inv_id, niranjan_id, ritesh_id, "career_former", "CFO Leadership Transition at HUL", "Oct – Nov 2025", "Niranjan Gupta succeeded Ritesh Tiwari as HUL ED Finance & CFO on Nov 1, 2025.", "https://www.hul.co.in", overlap_verified=True),

        # Cat E: Education & Institutional
        _edge(inv_id, priya_id, sibm_id, "education_institutional", "MBA in Marketing from SIBM Pune", "Alumni", "Priya Nair earned her MBA in Marketing from Symbiosis Institute of Business Management (SIBM), Pune.", "https://www.hul.co.in"),
        _edge(inv_id, priya_id, hbs_id, "education_institutional", "Executive Education at Harvard Business School", "Alumni", "Priya Nair completed executive leadership education at Harvard Business School.", "https://www.hul.co.in"),
        _edge(inv_id, ranjay_id, hbs_id, "education_institutional", "Professor of Business Administration at Harvard Business School", "Current", "Ranjay Gulati is a faculty professor at Harvard Business School and HUL Independent Director.", "https://www.hul.co.in"),
        _edge(inv_id, sanjiv_id, ficci_id, "education_institutional", "Former President of FICCI (Industry Leadership)", "Former President", "Sanjiv Mehta served as President of FICCI representing Indian industry.", "https://www.hul.co.in"),

        # Cat F: Publicly Documented Professional Associations
        _edge(inv_id, priya_id, fernando_id, "public_social", "Documented ULE leadership collaboration on Unilever Growth Action Plan", "2023 – Present", "Unilever official leadership disclosures document Priya Nair's close executive collaboration on ULE growth strategy.", "https://www.unilever.com", source_type="official_company", confidence_level="high"),
        _edge(inv_id, priya_id, ranjay_id, "public_social", "Shared HBS leadership connection & HUL Board governance", "2025 – Present", "Both share Harvard Business School affiliation alongside HUL Board governance collaboration.", "https://www.hul.co.in", confidence_level="possible_inferred", is_confirmed=False),
    ]

    for e in edges:
        db.upsert_edge(e)

    db.update_investigation(
        inv_id,
        verified_target_name="Priya Nair",
        verified_target_title="CEO and Managing Director",
        verification_status="resolved_from_role",
        verification_summary=(
            "Resolved 'Current CEO' to Priya Nair, who assumed office as CEO & Managing Director of Hindustan Unilever Limited "
            "on August 1, 2025 (succeeding Rohit Jawa)."
        ),
        status="completed",
        target_node_id=priya_id,
    )
    db.add_log(inv_id, "verify", "Resolved 'Current CEO' of HUL to Priya Nair (assumed office Aug 1, 2025, succeeding Rohit Jawa).")
    db.add_log(inv_id, "complete", "HUL Level 3 relationship network verified with cross-board paths to Infosys, Unilever PLC, Fractal Analytics, and Delhivery.")
    return db.get_investigation(inv_id)  # type: ignore[return-value]


def seed_infosys_investigation(db: GraphDatabase, force: bool = False) -> dict[str, Any]:
    """Create the second verified demonstration company: Infosys Limited (Salil Parekh)."""
    inv_id = "inv_infosys_salil_parekh"
    existing = db.get_investigation(inv_id)
    if existing and not force:
        return existing
    if existing and force:
        db.delete_investigation(inv_id)

    offering = "Enterprise Cloud Security & GenAI Platform Engineering"
    db.create_investigation(
        company_name="Infosys Limited",
        company_website="https://www.infosys.com",
        target_input_name="Salil Parekh",
        target_input_title="CEO and Managing Director",
        sales_offering=offering,
        depth_mode="level_2",
        inv_id=inv_id,
        is_demo=True,
    )

    def add_node(
        name: str,
        node_type: str,
        title: str,
        company: str,
        depth: int,
        summary: str,
        career: list[dict] | None = None,
        education: list[dict] | None = None,
        boards: list[dict] | None = None,
        contacts: list[dict] | None = None,
        sources: list[str] | None = None,
        is_target: bool = False,
        location: str = "Bengaluru, India",
    ) -> str:
        score, reason = score_sales_relevance(title, summary, offering, depth=depth)
        node_id = make_entity_id(inv_id, node_type, name)
        db.upsert_node(
            EntityNode(
                id=node_id,
                investigation_id=inv_id,
                name=name,
                node_type=node_type,
                current_title=title,
                current_company=company,
                location=location,
                summary=summary,
                career_history=career or [],
                education=education or [],
                board_memberships=boards or [],
                contact_channels=contacts or [],
                sales_relevance_score=score,
                sales_relevance_reason=reason,
                depth=depth,
                is_target=is_target,
                expanded=True,
                verification_status="verified",
                source_urls=sources or [],
                last_verified_date=today_iso(),
            )
        )
        return node_id

    salil_id = add_node(
        "Salil Parekh", "person", "CEO and Managing Director", "Infosys Limited", 0,
        "CEO and Managing Director of Infosys Limited since January 2018. Previously Deputy CEO and Member of the Group Executive Board at Capgemini (2000–2017) and Partner at Ernst & Young (1992–2000).",
        career=[
            {"company": "Infosys Limited", "title": "CEO and Managing Director", "start_year": 2018, "is_current": True, "verified": True, "source_url": "https://www.infosys.com"},
            {"company": "Capgemini", "title": "Deputy CEO & Group Executive Board Member", "start_year": 2000, "end_year": 2017, "is_current": False, "verified": True, "source_url": "https://www.infosys.com"},
            {"company": "Ernst & Young", "title": "Partner, Consulting Practice", "start_year": 1992, "end_year": 2000, "is_current": False, "verified": True, "source_url": "https://www.infosys.com"},
        ],
        education=[
            {"institution": "IIT Bombay", "degree": "B.Tech", "field_of_study": "Aeronautical Engineering", "graduation_year": 1986, "year_verified": True, "source_url": "https://www.iitbombay.org"},
            {"institution": "Cornell University", "degree": "Master of Engineering", "field_of_study": "Computer Science & Mechanical Engineering", "graduation_year": 1988, "year_verified": True, "source_url": "https://www.infosys.com"},
        ],
        contacts=[
            {"channel_type": "official_bio_page", "value": "https://www.infosys.com/about/management-profiles/salil-parekh.html", "label": "Infosys Official Executive Profile", "verified": True, "is_inferred": False, "source_url": "https://www.infosys.com"},
            {"channel_type": "inferred_email", "value": "salil.parekh@infosys.com", "label": "Inferred Corporate Format (Unverified — Do Not Treat as Confirmed)", "verified": False, "is_inferred": True, "source_url": "https://www.infosys.com"},
        ],
        sources=["https://www.infosys.com"], is_target=True,
    )

    infy_id = add_node("Infosys Limited", "company", "Primary Target Account", "Infosys Limited", 1, "Global digital services, cloud, and AI consulting corporation headquartered in Bengaluru.", sources=["https://www.infosys.com"])
    nandan_id = add_node("Nandan Nilekani", "person", "Non-Executive Chairman & Co-Founder", "Infosys Limited", 1, "Co-Founder & Non-Executive Chairman of Infosys Limited; former Chairman of UIDAI (Aadhaar).", sources=["https://www.infosys.com"])
    nitin_id = add_node("Nitin Paranjpe", "person", "Non-Executive Vice Chairman & Independent Director", "Infosys Limited", 1, "Non-Executive Vice Chairman & Independent Director at Infosys; also Non-Executive Chairman of Hindustan Unilever Limited.", sources=["https://www.infosys.com", "https://www.hul.co.in"])
    sundaram_id = add_node("D. Sundaram", "person", "Lead Independent Director", "Infosys Limited", 1, "Lead Independent Director at Infosys Limited; previously Vice Chairman & CFO of Hindustan Unilever Limited (retired 2009).", career=[{"company": "Infosys Limited", "title": "Lead Independent Director", "start_year": 2017, "is_current": True, "verified": True}, {"company": "Hindustan Unilever Limited", "title": "Vice Chairman & CFO", "start_year": 1975, "end_year": 2009, "is_current": False, "verified": True}], sources=["https://www.infosys.com"])
    bobby_id = add_node("Bobby Parikh", "person", "Independent Director", "Infosys Limited", 1, "Independent Director at Infosys Limited, HUL, and Biocon Limited; Managing Partner at Bobby Parikh Associates.", sources=["https://www.infosys.com"])
    ashiss_id = add_node("Ashiss Kumar Dash", "person", "CEO Designate", "Infosys Limited", 1, "Designated CEO Designate of Infosys Limited to assume CEO role April 2027; previously Segment Head EURS.", sources=["https://www.infosys.com"])
    jayesh_id = add_node("Jayesh Sanghrajka", "person", "Chief Financial Officer", "Infosys Limited", 1, "Chief Financial Officer of Infosys Limited.", sources=["https://www.infosys.com"])
    inderpreet_id = add_node("Inderpreet Sawhney", "person", "Chief Legal Officer & Chief Compliance Officer", "Infosys Limited", 1, "Group General Counsel, Chief Legal Officer & Chief Compliance Officer at Infosys.", sources=["https://www.infosys.com"])
    balakrishna_id = add_node("Balakrishna D.R.", "person", "Head – Global Services & AI/Cloud Delivery", "Infosys Limited", 1, "Executive Vice President & Head of Global Services at Infosys.", sources=["https://www.infosys.com"])

    capgemini_id = add_node("Capgemini", "company", "Previous Employer (2000–2017)", "Capgemini", 1, "French multinational IT consulting firm where Salil Parekh served as Deputy CEO & Group Executive Board member until 2017.", location="Paris, France", sources=["https://www.infosys.com"])
    ey_id = add_node("Ernst & Young (EY)", "company", "Previous Employer (1992–2000)", "Ernst & Young", 1, "Global consulting & accounting firm where Salil Parekh was Partner before EY Consulting merged with Capgemini in 2000.", sources=["https://www.infosys.com"])
    iitb_id = add_node("IIT Bombay", "institution", "Alma Mater (B.Tech 1986)", "IIT Bombay", 1, "Indian Institute of Technology Bombay — Salil Parekh graduated in 1986 (Aeronautical Engineering); Nandan Nilekani is also an IIT Bombay alumnus.", location="Mumbai, India", sources=["https://www.iitbombay.org"])
    cornell_id = add_node("Cornell University", "institution", "Alma Mater (M.Eng 1988)", "Cornell University", 1, "Cornell University — Salil Parekh earned dual Master of Engineering degrees in CS & Mechanical Engineering in 1988.", location="Ithaca, NY, USA", sources=["https://www.infosys.com"])
    hul_id = add_node("Hindustan Unilever Limited", "company", "Cross-Board & Governance Link", "Hindustan Unilever Limited", 2, "Connected to Infosys Board via Non-Executive Chairman Nitin Paranjpe, Independent Director Bobby Parikh, and former HUL Vice Chairman D. Sundaram.", sources=["https://www.hul.co.in"])

    edges = [
        _edge(inv_id, salil_id, infy_id, "current_company", "CEO and Managing Director of Infosys", "Jan 2018 – Present", "Salil Parekh has served as CEO & MD of Infosys Limited since January 2, 2018.", "https://www.infosys.com"),
        _edge(inv_id, salil_id, ashiss_id, "current_company", "CEO Succession & Executive Leadership", "Current", "Ashiss Kumar Dash named CEO Designate working alongside Salil Parekh.", "https://www.infosys.com"),
        _edge(inv_id, salil_id, jayesh_id, "current_company", "Executive Leadership & CFO", "Current", "Jayesh Sanghrajka serves as Chief Financial Officer of Infosys.", "https://www.infosys.com"),
        _edge(inv_id, salil_id, inderpreet_id, "current_company", "Chief Legal & Compliance Officer", "Current", "Inderpreet Sawhney leads global legal and compliance at Infosys.", "https://www.infosys.com"),
        _edge(inv_id, salil_id, balakrishna_id, "current_company", "Head of Global Services (AI & Cloud Delivery)", "Current", "Balakrishna D.R. leads Global Services execution under Salil Parekh.", "https://www.infosys.com"),
        _edge(inv_id, salil_id, nandan_id, "board", "Board Governance: Co-Founder & Chairman with CEO", "2018 – Present", "Nandan Nilekani is Non-Executive Chairman of the Infosys Board.", "https://www.infosys.com"),
        _edge(inv_id, salil_id, nitin_id, "board", "Infosys Board Vice Chairman & Independent Director", "2024 – Present", "Nitin Paranjpe serves as Non-Executive Vice Chairman on Infosys Board.", "https://www.infosys.com"),
        _edge(inv_id, salil_id, sundaram_id, "board", "Infosys Lead Independent Director", "2018 – Present", "D. Sundaram serves as Lead Independent Director of Infosys Limited.", "https://www.infosys.com"),
        _edge(inv_id, salil_id, bobby_id, "board", "Infosys Board Independent Director", "2018 – Present", "Bobby Parikh serves as Independent Director on Infosys Board.", "https://www.infosys.com"),
        _edge(inv_id, nitin_id, hul_id, "board", "Non-Executive Chairman of HUL", "2022 – Present", "Nitin Paranjpe concurrently chairs Hindustan Unilever Limited.", "https://www.hul.co.in"),
        _edge(inv_id, bobby_id, hul_id, "board", "Independent Director of HUL", "Dec 2025 – Present", "Bobby Parikh serves on the HUL Board alongside Infosys.", "https://www.hul.co.in"),
        _edge(inv_id, sundaram_id, hul_id, "career_former", "Former Vice Chairman & CFO of HUL (1975–2009)", "1975 – 2009", "D. Sundaram spent 34 years at HUL retiring as Vice Chairman & CFO in 2009.", "https://www.infosys.com", overlap_verified=True),
        _edge(inv_id, salil_id, capgemini_id, "career_former", "Deputy CEO & Group Executive Board (2000–2017)", "2000 – 2017", "Salil Parekh served on Capgemini's Group Executive Board and as Deputy CEO before Infosys.", "https://www.infosys.com"),
        _edge(inv_id, salil_id, ey_id, "career_former", "Partner, Consulting Practice (1992–2000)", "1992 – 2000", "Parekh was a Partner at EY Consulting prior to its 2000 acquisition by Capgemini.", "https://www.infosys.com"),
        _edge(inv_id, salil_id, iitb_id, "education_institutional", "B.Tech Aeronautical Engineering (Class of 1986)", "1986", "Verified B.Tech graduation in 1986 from IIT Bombay.", "https://www.iitbombay.org"),
        _edge(inv_id, nandan_id, iitb_id, "education_institutional", "IIT Bombay Alumnus", "Alumni", "Nandan Nilekani is also an alumnus of IIT Bombay.", "https://www.infosys.com"),
        _edge(inv_id, salil_id, cornell_id, "education_institutional", "Dual Master of Engineering (Class of 1988)", "1988", "Verified dual M.Eng degrees in Computer Science & Mechanical Engineering from Cornell University in 1988.", "https://www.infosys.com"),
    ]
    for e in edges:
        db.upsert_edge(e)

    db.update_investigation(
        inv_id,
        verified_target_name="Salil Parekh",
        verified_target_title="CEO and Managing Director",
        verification_status="verified",
        verification_summary="Verified Salil Parekh as CEO & Managing Director of Infosys Limited (since Jan 2018).",
        status="completed",
        target_node_id=salil_id,
    )
    db.add_log(inv_id, "verify", "Verified Salil Parekh as CEO & MD of Infosys Limited.")
    db.add_log(inv_id, "complete", "Infosys Limited relationship network loaded and verified.")
    return db.get_investigation(inv_id)  # type: ignore[return-value]


def ensure_demo_accounts(db: GraphDatabase) -> None:
    """Idempotently ensure HUL and Infosys demo accounts exist without duplicating data."""
    seed_hul_investigation(db, force=False)
    seed_infosys_investigation(db, force=False)
    db.update_investigation("inv_hul_priya_nair", is_demo=1)
    db.update_investigation("inv_infosys_salil_parekh", is_demo=1)
