"""Research Planner: Generates multi-category search & verification plans."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class ResearchTask:
    query: str
    category: str
    priority: float
    rationale: str


@dataclass
class ResearchPlan:
    target_name: str
    company_name: str
    target_title: str
    sales_offering: str
    depth_mode: str
    verification_queries: list[str] = field(default_factory=list)
    category_tasks: list[ResearchTask] = field(default_factory=list)


class ResearchPlanner:
    """Builds structured research plans for target verification and recursive discovery."""

    def build_target_verification_plan(
        self,
        company_name: str,
        target_name: str,
        target_title: str,
        company_website: str = "",
        sales_offering: str = "",
        depth_mode: str = "level_2",
    ) -> ResearchPlan:
        is_generic_role = target_name.strip().lower() in {
            "current ceo",
            "ceo",
            "managing director",
            "md",
            "ceo and managing director",
            "chief executive officer",
        }
        if is_generic_role:
            verification_queries = [
                f'"{company_name}" current CEO Managing Director',
                f'"{company_name}" leadership board of directors',
                f'{company_name} "Chief Executive Officer"',
            ]
        else:
            verification_queries = [
                f'"{target_name}" "{company_name}" {target_title}',
                f'"{target_name}" "{company_name}" biography profile',
                f'"{company_name}" leadership team "{target_name}"',
            ]

        if company_website:
            domain = company_website.replace("https://", "").replace("http://", "").split("/")[0]
            verification_queries.insert(0, f'site:{domain} leadership OR board OR "{target_name if not is_generic_role else "CEO"}"')

        return ResearchPlan(
            target_name=target_name,
            company_name=company_name,
            target_title=target_title,
            sales_offering=sales_offering,
            depth_mode=depth_mode,
            verification_queries=verification_queries,
            category_tasks=[],
        )

    def build_person_research_tasks(
        self,
        person_name: str,
        company_name: str = "",
        title: str = "",
        sales_offering: str = "",
        is_primary_target: bool = False,
    ) -> list[ResearchTask]:
        tasks: list[ResearchTask] = []
        base = f'"{person_name}"'
        comp = f'"{company_name}"' if company_name else ""

        # Category A: Current Company Leadership & Collaborators
        if is_primary_target and company_name:
            tasks.append(
                ResearchTask(
                    query=f'{comp} "Executive Leadership" OR "Management Committee" OR "Board of Directors"',
                    category="current_company",
                    priority=1.0,
                    rationale="Discover current executive leadership team and direct division heads",
                )
            )
            tasks.append(
                ResearchTask(
                    query=f'{comp} Chief Information Officer OR Chief Technology Officer OR Chief Digital Officer OR "Chief Data"',
                    category="current_company",
                    priority=0.96,
                    rationale="Identify technology, AI, IT, data, digital, and strategy decision makers",
                )
            )
        else:
            tasks.append(
                ResearchTask(
                    query=f'{base} {comp} executive leadership OR team OR colleagues'.strip(),
                    category="current_company",
                    priority=0.90,
                    rationale="Verify current role, organization, and executive peers",
                )
            )

        # Category B: Board & Governance
        tasks.append(
            ResearchTask(
                query=f'{base} "board of directors" OR "independent director" OR "non-executive" OR committee',
                category="board",
                priority=0.92,
                rationale="Discover board memberships, governance committees, and co-directors",
            )
        )
        if is_primary_target and company_name:
            tasks.append(
                ResearchTask(
                    query=f'{comp} "Board of Directors" "Independent Director" "Chairman"',
                    category="board",
                    priority=0.95,
                    rationale="Map full board of directors and governance committees",
                )
            )

        # Category C: Investor & Parent Company
        if company_name:
            tasks.append(
                ResearchTask(
                    query=f'{comp} "parent company" OR "majority shareholder" OR "institutional investor" OR "group executive"',
                    category="investor_parent",
                    priority=0.86,
                    rationale="Identify parent-company executives, major investors, and affiliated group leaders",
                )
            )

        # Category D: Career & Former Colleagues
        tasks.append(
            ResearchTask(
                query=f'{base} career history "previously" OR "former" OR "succeeded" OR "prior to"',
                category="career_former",
                priority=0.88,
                rationale="Trace previous employers, career timeline, predecessors, and overlapping colleagues",
            )
        )

        # Category E: Education & Institutional
        tasks.append(
            ResearchTask(
                query=f'{base} education university MBA alumnus OR "CII" OR "FICCI" OR "World Economic Forum"',
                category="education_institutional",
                priority=0.78,
                rationale="Verify educational institutions, degree history, and industry associations",
            )
        )

        # Category F: Publicly Documented Mentors / Collaborators
        tasks.append(
            ResearchTask(
                query=f'{base} mentor OR advisor OR interview "worked closely with" OR collaborated',
                category="public_social",
                priority=0.72,
                rationale="Identify publicly documented mentors, advisors, and long-term collaborators",
            )
        )

        # Sales-context targeted discovery
        if sales_offering:
            tasks.append(
                ResearchTask(
                    query=f'{comp or base} {sales_offering} transformation OR digital OR partnership OR technology',
                    category="current_company",
                    priority=0.89,
                    rationale=f"Find stakeholders aligned with offering: {sales_offering}",
                )
            )

        tasks.sort(key=lambda t: t.priority, reverse=True)
        return tasks
