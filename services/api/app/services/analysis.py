"""
Analysis Engine Service
Orchestrates compliance analysis using LLM + RAG
"""

import logging
from typing import List, Dict, Any, Optional
from uuid import UUID
from sqlalchemy.orm import Session

from app.models import Submission, AnalysisRun, Finding, Ruleset, File
from app.services.knowledge_base import KnowledgeBaseService
from app.services.llm import LLMService
from app.services.submission_profile import SubmissionProfileGenerator
from app.grounding.evidence import build_evidence, merge_excerpts, retrieval_queries, select_for_check
from app.grounding.model_plan import add_usage
from app.grounding import run_record
from app.core import audit, i18n
from app.core.i18n import tr
from app.grounding.findings import (
    clean_not_assessed, fit_to_budget, location_of, regulation_ids, validate_findings,
)
from app.rules.citations import lookup
from app.rules.library import load_rulebooks
from app.core.config import settings
from app.services.accessibility_analyzer import AccessibilityAnalyzer
from app.services.fire_safety_analyzer import FireSafetyAnalyzer

logger = logging.getLogger(__name__)


def combine_coverage(rules: Dict[str, Any], model: Dict[str, Any]) -> Dict[str, Any]:
    """
    One coverage record for a check that ran fixed rules and then the model.

    The rules always run, so the check counts as assessed even when the model
    pass could not; that pass's reason is kept so the gap stays visible.
    """
    rule_count = int(rules.get("findings") or 0)
    if model.get("status") != "assessed":
        return {
            **rules,
            "model_pass": {k: model[k] for k in ("status", "reason", "action") if model.get(k)},
            **{k: model[k] for k in ("model", "provider", "effort", "usage") if model.get(k)},
        }
    return {
        **model,
        "method": "rules_and_model",
        "files_read": rules.get("files_read"),
        "checks_performed": rules.get("checks_performed", []),
        "rulebooks": rules.get("rulebooks", []),
        "rule_findings": rule_count,
        "model_findings": int(model.get("findings") or 0),
        "findings": rule_count + int(model.get("findings") or 0),
    }


class AnalysisEngine:
    """Engine for analyzing building submissions for compliance"""
    
    def __init__(self, db: Session):
        self.db = db
        self.kb_service = KnowledgeBaseService(db)
        self.llm_service = LLMService()
        self._coverage: Dict[str, Dict[str, Any]] = {}
        self.profile_generator = SubmissionProfileGenerator(db)
        self.fire_safety_analyzer = FireSafetyAnalyzer()
        self.accessibility_analyzer = AccessibilityAnalyzer()
    
    async def analyze_submission(
        self,
        submission_id: UUID,
        ruleset_ids: Optional[List[UUID]] = None,
        check_types: Optional[List[str]] = None,
        started_by: Optional[str] = None,
    ) -> AnalysisRun:
        """
        Analyze submission for compliance
        
        Args:
            submission_id: Submission to analyze
            ruleset_ids: Optional specific rulesets to apply
            check_types: Optional specific checks (fire_safety, accessibility, etc.)
            
        Returns:
            AnalysisRun record with findings
        """
        # Get submission
        submission = self.db.query(Submission).filter(
            Submission.id == submission_id
        ).first()
        
        if not submission:
            raise ValueError(f"Submission {submission_id} not found")
        
        # Get org_id from project
        from app.models import Project
        project = self.db.query(Project).filter(Project.id == submission.project_id).first()
        if not project:
            raise ValueError(f"Project not found for submission {submission_id}")
        
        # Check for existing running/failed analysis run to reuse (for retries)
        analysis_run = self.db.query(AnalysisRun).filter(
            AnalysisRun.submission_id == submission_id,
            AnalysisRun.status.in_(["running", "failed"])
        ).order_by(AnalysisRun.created_at.desc()).first()
        
        if analysis_run:
            # Reuse existing run for retry
            logger.info(f"Reusing existing analysis run {analysis_run.id} for submission {submission_id}")
            analysis_run.status = "running"
            analysis_run.error_message = None
        else:
            # Create new analysis run
            analysis_run = AnalysisRun(
                submission_id=submission_id,
                org_id=project.org_id,
                status="running",
                config={
                    "check_types": check_types or [],
                    "ruleset_ids": [str(r) for r in (ruleset_ids or [])]
                }
            )
            self.db.add(analysis_run)

        # Exactly what this run is given, so its result can be explained and recognised as out of date
        analysis_run.config = {
            **(analysis_run.config or {}),
            "inputs": self.current_inputs(submission, project.org_id),
            "started_by": started_by,
        }
        self.db.commit()
        self.db.refresh(analysis_run)
        
        logger.info(f"Starting analysis run {analysis_run.id} for submission {submission_id}")

        # Everything this run writes for people is in the language recorded on it
        language = i18n.enter(i18n.of_run(analysis_run.config))
        try:
            # Generate/get submission profile
            profile = submission.profile if submission.profile else None
            
            if not profile:
                logger.info("Generating submission profile...")
                profile = self.profile_generator.generate_profile(submission_id)
            
            # Determine check types
            if not check_types:
                check_types = self._determine_check_types(submission, profile)
            
            logger.info(f"Running checks: {check_types}")
            
            # Initialize progress tracking
            total_checks = len(check_types)
            analysis_run.config = {
                "check_types": check_types,
                "ruleset_ids": [str(r) for r in (ruleset_ids or [])],
                "total_checks": total_checks,
                "checks_completed": [],
                "progress": 0,
                "current_step": None,
                "inputs": (analysis_run.config or {}).get("inputs"),
                "started_by": started_by,
            }
            self.db.commit()
            self.db.refresh(analysis_run)
            
            # Run each check
            all_findings = []
            self._coverage = {}
            
            for idx, check_type in enumerate(check_types):
                # Calculate progress range for this check
                check_start_progress = int((idx / total_checks) * 100)
                check_end_progress = int(((idx + 1) / total_checks) * 100)
                progress_range = check_end_progress - check_start_progress
                
                # Update progress before starting check (0% of check)
                config = analysis_run.config.copy()
                config["current_step"] = check_type
                config["progress"] = check_start_progress
                analysis_run.config = config
                self.db.commit()
                self.db.refresh(analysis_run)
                
                logger.info(f"Running check {idx + 1}/{total_checks}: {check_type} (Progress: {analysis_run.config['progress']}%)")
                
                findings = await self._run_check(
                    submission_id=submission_id,
                    profile=profile,
                    check_type=check_type,
                    analysis_run_id=analysis_run.id,
                    progress_callback=lambda sub_progress: self._update_check_progress(
                        analysis_run, check_start_progress, progress_range, sub_progress
                    )
                )
                all_findings.extend(findings)
                
                # Update progress after completing check (100% of check)
                config = analysis_run.config.copy()
                completed_checks = config.get("checks_completed", [])
                if isinstance(completed_checks, int):  # Backwards compatibility
                    completed_checks = []
                # A new list each time: appending in place leaves the JSON column
                # looking unchanged, and the first check was never recorded.
                config["checks_completed"] = list(completed_checks) + [check_type]
                config["coverage"] = {
                    **(config.get("coverage") or {}),
                    check_type: self._coverage.get(check_type) or {
                        "status": "assessed", "findings": len(findings),
                    },
                }
                config["progress"] = check_end_progress
                analysis_run.config = config
                self.db.commit()
                self.db.refresh(analysis_run)
            
            config = analysis_run.config.copy()
            config["current_step"] = "completed"
            config["progress"] = 100
            # What the model calls of this run used, summed over its checks
            used = None
            for coverage in (config.get("coverage") or {}).values():
                used = add_usage(used, coverage.get("usage"))
            if used:
                config["usage"] = used
            analysis_run.config = config
            analysis_run.total_findings = len(all_findings)
            # A revision is measured against the last completed review; decisions made on unchanged drawings stand
            against = {}
            try:
                from app.services import revision
                self.db.flush()
                against = revision.carry_over(self.db, analysis_run)
                config = analysis_run.config.copy()
            except Exception:
                logger.exception(f"Could not compare run {analysis_run.id} with the review before it")
            analysis_run.status = "completed"
            audit.record(self.db, "analysis.completed", org_id=project.org_id, actor_email=started_by,
                         resource=("analysis_run", analysis_run.id),
                         details={
                             "submission": submission.name, "submission_id": submission.id,
                             "findings": len(all_findings),
                             "checks": {name: c.get("status") for name, c in (config.get("coverage") or {}).items()},
                             "files": [f["name"] for f in config.get("inputs", {}).get("files", [])],
                             "rulebooks": config.get("inputs", {}).get("rulebooks", []),
                             "cost_usd": (used or {}).get("cost_usd"),
                             **({"against_review": against} if against else {}),
                         })

            self.db.commit()
            self.db.refresh(analysis_run)
            
            logger.info(f"Analysis run {analysis_run.id} completed with {len(all_findings)} findings")
            
            return analysis_run
        
        except Exception as e:
            logger.error(f"Analysis run {analysis_run.id} failed: {e}", exc_info=True)
            
            analysis_run.status = "failed"
            analysis_run.error_message = str(e)
            audit.record(self.db, "analysis.failed", org_id=project.org_id, actor_email=started_by,
                         resource=("analysis_run", analysis_run.id),
                         details={"submission": submission.name, "submission_id": submission.id,
                                  "error": str(e)[:500]})
            self.db.commit()
            
            raise

        finally:
            i18n.leave(language)
    
    def current_inputs(self, submission: Submission, org_id: UUID) -> Dict[str, Any]:
        """What an analysis of this submission would be given right now (see app.grounding.run_record)."""
        from sqlalchemy import func
        from app.services.regulation_pack import readable_by
        from app.grounding.findings import SYSTEM_PROMPT
        from app.models import KBChunk, KnowledgeSource

        files = self.db.query(File).filter(
            File.submission_id == submission.id,
            File.is_deleted == False,  # noqa: E712
        ).all()
        regulations = self.db.query(
            KnowledgeSource.id, KnowledgeSource.title, func.count(KBChunk.id)
        ).outerjoin(KBChunk, KBChunk.knowledge_source_id == KnowledgeSource.id).filter(
            readable_by(org_id),
            KnowledgeSource.is_deleted == False,  # noqa: E712
        ).group_by(KnowledgeSource.id, KnowledgeSource.title).all()
        return run_record.inputs(
            files=[{"id": f.id, "name": f.filename, "sha256": f.sha256, "size_bytes": f.size_bytes} for f in files],
            declared=submission.declared,
            rulebooks=[book.summary() for book in load_rulebooks().values()],
            regulations=[{"id": rid, "title": title, "excerpts": count} for rid, title, count in regulations],
            prompt=SYSTEM_PROMPT,
            language=self._language(org_id),
        )

    def _language(self, org_id: UUID) -> str:
        """The language the organization's findings are written in."""
        from app.models import Organization
        return i18n.normalise(self.db.query(Organization.language).filter(Organization.id == org_id).scalar())

    def _update_check_progress(
        self,
        analysis_run: AnalysisRun,
        check_start_progress: int,
        progress_range: int,
        sub_progress: int
    ):
        """Update progress within a single check"""
        # Calculate overall progress: start + (sub_progress% of range)
        overall_progress = check_start_progress + int((sub_progress / 100) * progress_range)
        
        config = analysis_run.config.copy()
        config["progress"] = overall_progress
        analysis_run.config = config
        self.db.commit()
        self.db.refresh(analysis_run)
        
        logger.info(f"Check progress updated to {overall_progress}% (sub: {sub_progress}%)")
    
    async def _run_check(
        self,
        submission_id: UUID,
        profile: Dict[str, Any],
        check_type: str,
        analysis_run_id: UUID,
        progress_callback: Optional[callable] = None
    ) -> List[Finding]:
        """Run a specific compliance check"""
        
        # Get submission with project to access org_id
        submission = self.db.query(Submission).join(
            Submission.project
        ).filter(
            Submission.id == submission_id
        ).first()
        
        if not submission or not submission.project:
            return []
        
        org_id = submission.project.org_id
        
        if check_type == "accessibility" and self._drawing_files(submission_id):
            # Fixed rules first, then the model against the accessibility regulations,
            # told what the rules already reported. Without drawings only the model runs.
            rule_findings = self._run_accessibility_rules(submission_id, profile, org_id, analysis_run_id)
            rules = self._coverage.get("accessibility") or {}
            model_findings = await self._run_model_check(
                submission_id, profile, check_type, org_id, analysis_run_id, progress_callback,
                already_reported=[(f.evidence or {}).get("title") or f.statement for f in rule_findings],
            )
            self._coverage["accessibility"] = combine_coverage(rules, self._coverage.get("accessibility") or {})
            return rule_findings + model_findings

        if check_type != "fire_safety":
            return await self._run_model_check(
                submission_id, profile, check_type, org_id, analysis_run_id, progress_callback,
            )

        if not self._drawing_files(submission_id):
            # Nothing to read: say so, instead of reporting what is "missing" from drawings that are not there
            reason = tr("No drawing has been uploaded. Add the plans (DWG, DXF, IFC or PDF) and run the analysis again.")
            logger.warning(f"Check fire_safety not_assessed: {reason}")
            self._coverage["fire_safety"] = {"status": "not_assessed", "reason": reason, "findings": 0}
            return []

        # Fire safety runs twice over the same drawings: fixed rules first, then the
        # model against the fire regulations, told what the rules already reported.
        def part(start: int, end: int):
            if not progress_callback:
                return None
            return lambda p: progress_callback(start + int(p * (end - start) / 100))

        rule_findings = await self._run_fire_safety_check(
            submission_id=submission_id,
            profile=profile,
            org_id=org_id,
            analysis_run_id=analysis_run_id,
            progress_callback=part(0, 50),
        )
        rules = self._coverage.get("fire_safety") or {}
        model_findings = await self._run_model_check(
            submission_id, profile, check_type, org_id, analysis_run_id, part(50, 100),
            already_reported=[(f.evidence or {}).get("title") or f.statement for f in rule_findings],
        )
        self._coverage["fire_safety"] = combine_coverage(rules, self._coverage.get("fire_safety") or {})
        return rule_findings + model_findings

    async def _run_model_check(
        self,
        submission_id: UUID,
        profile: Dict[str, Any],
        check_type: str,
        org_id: UUID,
        analysis_run_id: UUID,
        progress_callback: Optional[callable] = None,
        already_reported: Optional[List[str]] = None,
    ) -> List[Finding]:
        """Hold what was read from the drawings against the regulations, with the model, and save what holds up."""
        submission = self.db.query(Submission).filter(Submission.id == submission_id).first()
        all_facts = build_evidence(
            self._drawing_files(submission_id),
            declared=submission.declared if submission else None,
        )
        result = await self.model_pass(
            all_facts, profile, check_type, org_id,
            already_reported=already_reported, progress_callback=progress_callback,
        )
        self._coverage[check_type] = result["coverage"]

        findings = []
        for item in result["kept"]:
            citation = item["citation"]
            finding = Finding(
                analysis_run_id=analysis_run_id,
                severity=item["severity"],
                category=check_type,
                statement=item["title"] + ": " + item["description"],
                confidence=item["confidence"],
                evidence={
                    "title": item["title"],
                    "description": item["description"],
                    "location": location_of(item["facts"]),
                    "recommendation": item["recommendation"],
                    "method": "model_grounded",
                    "verified": item["verified"],
                    "numeric_check": item["numeric_check"],
                    "citation": citation,
                    "facts": item["facts"],
                    # Older screens and the PDF report read these two
                    "references": [f"{citation['source']}: \"{citation['quote']}\""],
                    "context_sources": [citation["source"]],
                },
                status="pending",
            )
            self.db.add(finding)
            findings.append(finding)

        try:
            self.db.commit()
        except Exception as e:
            self.db.rollback()
            logger.error(f"Failed to save findings for {check_type}: {e}")
            raise

        if progress_callback:
            progress_callback(100)
        return findings

    async def model_pass(
        self,
        all_facts: List[Dict[str, Any]],
        profile: Dict[str, Any],
        check_type: str,
        org_id: UUID,
        already_reported: Optional[List[str]] = None,
        progress_callback: Optional[callable] = None,
    ) -> Dict[str, Any]:
        """
        One model check, from facts to validated findings. Saves nothing.

        Returns {"kept": [...], "coverage": {...}}. The analysis saves the kept
        findings; the evaluation runner (scripts/run_eval.py) scores them, so
        what is measured is what runs.
        """
        category = self._get_category_for_check(check_type)
        choice = self.llm_service.choice(check_type)
        limits = self.llm_service.limits(choice)

        def not_assessed(reason: str, status: str = "not_assessed", **extra) -> Dict[str, Any]:
            """Record why this check produced nothing, so it never looks like a clean pass."""
            logger.warning(f"Check {check_type} {status}: {reason}")
            return {"kept": [], "coverage": {"status": status, "reason": reason, "findings": 0, **extra}}

        # 1. What was read from the drawings
        facts = select_for_check(all_facts, check_type, limit=limits["fact_limit"])
        if not facts:
            return not_assessed(
                tr("Nothing relevant to this check could be read from the uploaded drawings."),
                facts_read=len(all_facts),
            )

        # 2. The regulations to hold them against
        #    One search per kind of fact, so the excerpts are about what is on the drawing.
        per_query = max(3, limits["excerpt_limit"] // 2)
        result_sets = []
        for query in retrieval_queries(check_type, facts):
            result_sets.append(await self.kb_service.semantic_search(
                query=query, org_id=org_id, limit=per_query,
                category=category, min_similarity=0.5,
            ))
        context_chunks = merge_excerpts(result_sets, limits["excerpt_limit"])
        regulations = regulation_ids(context_chunks)
        if regulations:
            regulations, facts = fit_to_budget(
                regulations, facts,
                context_window=limits["context_window"],
                answer_tokens=limits["answer_tokens"],
            )
        logger.info(f"{check_type}: {len(facts)} facts, {len(regulations)} regulation excerpts")

        if not regulations:
            return not_assessed(
                tr("The knowledge base has no regulations for this topic{category}. "
                   "Add the relevant regulation to the knowledge base and run the analysis again.",
                   category=tr(" (category: {category})", category=tr(category)) if category else ""),
                action="add_regulation",
                facts_read=len(facts),
            )

        if progress_callback:
            progress_callback(30)

        # 3. Ask the model, then check every citation it gives
        analysis_result = await self.llm_service.analyze_compliance(
            check_type=check_type,
            submission_profile=profile,
            regulations=regulations,
            facts=facts,
            already_reported=already_reported,
        )
        asked = {
            "model": analysis_result.get("model"),
            "provider": analysis_result.get("provider"),
            "effort": analysis_result.get("effort"),
            "usage": analysis_result.get("usage"),
        }
        asked = {k: v for k, v in asked.items() if v is not None}

        if not analysis_result.get("success"):
            return not_assessed(
                analysis_result.get("error") or tr("The analysis did not complete."),
                status="failed",
                facts_read=len(facts),
                regulations_used=len(regulations),
                **asked,
            )

        kept, discarded = validate_findings(analysis_result.get("findings") or [], regulations, facts)
        open_items = clean_not_assessed(analysis_result.get("not_assessed"))

        if progress_callback:
            progress_callback(80)

        logger.info(
            f"{check_type}: kept {len(kept)} findings, discarded {len(discarded)}, "
            f"{len(open_items)} items not assessed"
        )
        return {
            "kept": kept,
            "coverage": {
                "status": "assessed",
                "method": "model_grounded",
                **asked,
                "facts_read": len(facts),
                "regulations_used": len(regulations),
                "sources": sorted({r["title"] for r in regulations}),
                "findings": len(kept),
                "discarded": discarded,
                "not_assessed": open_items,
                "truncated": bool(analysis_result.get("truncated")),
            },
        }

    def _verify_rule_citations(self, rule_findings: List[Dict[str, Any]], org_id: UUID) -> Dict[str, Dict[str, Any]]:
        """
        For each rule that reported and cites a clause, look its quote up in the
        organization's knowledge base. Found: the finding shows the source it
        was found in. Not found: the finding says so, and the reader knows the
        clause could not be checked against their copy of the regulation.
        """
        quotes = {}
        for finding in rule_findings:
            rule = finding.get("rule") or {}
            if rule.get("citation"):
                quotes[rule["id"]] = rule["citation"]["quote"]
        found = lookup(self.db, org_id, quotes.values())
        return {rule_id: found[quote] for rule_id, quote in quotes.items()}

    @staticmethod
    def _rule_evidence(rule: Optional[Dict[str, Any]], citations: Dict[str, Dict[str, Any]]) -> Optional[Dict[str, Any]]:
        """The rule reference stored on a finding, with the outcome of the citation lookup."""
        if not rule:
            return None
        rule = dict(rule)
        if rule.get("citation"):
            rule["citation"] = {**rule["citation"], **citations.get(rule["id"], {"verified": False})}
        return rule

    def _drawing_files(self, submission_id: UUID) -> List[Dict[str, Any]]:
        """Parsed metadata of the submission's drawings, in the shape the analyzers take."""
        files = self.db.query(File).filter(
            File.submission_id == submission_id,
            File.is_deleted == False,  # noqa: E712  a removed drawing is no longer part of the submission
        ).all()
        out = []
        for file in files:
            ext = file.filename.rsplit('.', 1)[-1].lower() if '.' in file.filename else ''
            if ext in ("dwg", "dxf", "ifc", "pdf"):
                out.append({
                    "file_name": file.filename,
                    "file_type": ext,
                    "data": file.parsed_metadata or {},
                })
        return out

    def _run_accessibility_rules(self, submission_id: UUID, profile: Dict[str, Any], org_id: UUID,
                                 analysis_run_id: UUID) -> List[Finding]:
        """The accessibility rules of the library, on what was read from the drawings."""
        cad_files_metadata = self._drawing_files(submission_id)
        submission = self.db.query(Submission).filter(Submission.id == submission_id).first()
        analysis = self.accessibility_analyzer.analyze(
            submission_profile=profile,
            cad_files_metadata=cad_files_metadata,
            declared=submission.declared if submission else None,
        )
        citations = self._verify_rule_citations(analysis["findings"], org_id)
        findings = []
        for finding_data in analysis["findings"]:
            finding = Finding(
                analysis_run_id=analysis_run_id,
                severity=finding_data.get("severity", "info"),
                category="accessibility",
                statement=finding_data.get("title", "") + ": " + finding_data.get("description", ""),
                confidence=finding_data.get("confidence", 0.7),
                evidence={
                    "title": finding_data.get("title", ""),
                    "description": finding_data.get("description", ""),
                    "location": finding_data.get("location"),
                    "recommendation": finding_data.get("recommendation"),
                    "references": finding_data.get("references", []),
                    "rule": self._rule_evidence(finding_data.get("rule"), citations),
                    "marks": finding_data.get("marks") or [],
                },
                status="pending",
            )
            self.db.add(finding)
            findings.append(finding)
        try:
            self.db.commit()
        except Exception as e:
            self.db.rollback()
            logger.error(f"Failed to save accessibility findings: {e}")
            raise
        self._coverage["accessibility"] = {
            "status": "assessed",
            "method": "rules",
            "files_read": len(cad_files_metadata),
            "checks_performed": analysis["checks_performed"],
            "findings": len(findings),
            "rulebooks": [book.summary() for book in load_rulebooks().values()
                          if any(r.check == "accessibility" for r in book.rules.values())],
        }
        return findings

    async def _run_fire_safety_check(
        self,
        submission_id: UUID,
        profile: Dict[str, Any],
        org_id: UUID,
        analysis_run_id: UUID,
        progress_callback: Optional[callable] = None
    ) -> List[Finding]:
        """Run specialized fire safety check with CAD analysis"""
        
        logger.info(f"Running specialized fire safety check for submission {submission_id}")
        
        cad_files_metadata = self._drawing_files(submission_id)
        submission = self.db.query(Submission).filter(Submission.id == submission_id).first()

        if progress_callback:
            progress_callback(20)
        
        # Get knowledge base context for fire safety
        query = self._build_check_query("fire_safety", profile)
        context_chunks = await self.kb_service.semantic_search(
            query=query,
            org_id=org_id,
            limit=10,  # Get more context for fire safety
            category="fire_safety",
            min_similarity=0.5
        )

        # Also search for fire resistance specifically
        resistance_query = "fire resistance REI EI ratings requirements structural elements walls floors"
        resistance_context = await self.kb_service.semantic_search(
            query=resistance_query,
            org_id=org_id,
            limit=5,
            category="fire_safety",
            min_similarity=0.5
        )

        # Combine text context
        all_context = context_chunks + resistance_context

        # Visual RAG: find relevant diagrams (fire compartmentation plans, escape routes, etc.)
        image_context = await self.kb_service.semantic_search_images(
            query=query,
            org_id=org_id,
            limit=6,
            category="fire_safety",
            min_similarity=0.4,
        )

        # Also search images for fire resistance / structural elements
        resistance_image_context = await self.kb_service.semantic_search_images(
            query=resistance_query,
            org_id=org_id,
            limit=4,
            category="fire_safety",
            min_similarity=0.4,
        )

        # Deduplicate images by image_id
        seen_ids: set = set()
        all_image_context = []
        for img in image_context + resistance_image_context:
            if img["image_id"] not in seen_ids:
                seen_ids.add(img["image_id"])
                all_image_context.append(img)

        logger.info(
            f"Fire safety: {len(all_context)} text chunks + {len(all_image_context)} images retrieved"
        )

        if progress_callback:
            progress_callback(40)

        # Run specialized fire safety analysis
        fire_analysis = self.fire_safety_analyzer.analyze_fire_safety(
            submission_profile=profile,
            cad_files_metadata=cad_files_metadata,
            kb_context=all_context,
            declared=submission.declared if submission else None,
        )
        rule_findings = fire_analysis.get("findings", [])
        citations = self._verify_rule_citations(rule_findings, org_id)

        if progress_callback:
            progress_callback(70)

        # Create finding records from fire safety analysis
        findings = []

        for finding_data in fire_analysis.get("findings", []):
            finding = Finding(
                analysis_run_id=analysis_run_id,
                severity=finding_data.get("severity", "info"),
                category="fire_safety",
                statement=finding_data.get("title", "") + ": " + finding_data.get("description", ""),
                confidence=finding_data.get("confidence", 0.8),
                evidence={
                    "title": finding_data.get("title", ""),
                    "description": finding_data.get("description", ""),
                    "location": finding_data.get("location"),
                    "recommendation": finding_data.get("recommendation"),
                    "references": finding_data.get("references", []),
                    "rule": self._rule_evidence(finding_data.get("rule"), citations),
                    "marks": finding_data.get("marks") or [],
                    "fire_safety_analysis": {
                        "legend_analysis": fire_analysis.get("legend_analysis", []),
                        "checks_performed": fire_analysis.get("checks_performed", []),
                        "compliance_summary": fire_analysis.get("compliance_summary", {}),
                    },
                    "context_sources": [
                        c.get("source", {}).get("title", "Unknown")
                        for c in all_context[:5]
                    ],
                    "image_references": [
                        {
                            "image_index": img.get("image_index"),
                            "source": img.get("source", {}).get("title", "Unknown"),
                            "similarity": round(img.get("similarity", 0), 3),
                            "ocr_excerpt": (img.get("ocr_text") or "")[:200],
                            "url": img.get("presigned_url"),
                        }
                        for img in all_image_context
                    ],
                },
                status="pending",
            )
            
            self.db.add(finding)
            findings.append(finding)

        try:
            self.db.commit()
        except Exception as e:
            self.db.rollback()
            logger.error(f"Failed to save fire safety findings: {e}")
            raise

        if progress_callback:
            progress_callback(100)

        self._coverage["fire_safety"] = {
            "status": "assessed",
            "method": "rules",
            "files_read": len(cad_files_metadata),
            "regulations_used": len(all_context),
            "sources": sorted({(c.get("source") or {}).get("title") or "Unknown" for c in all_context}),
            "checks_performed": fire_analysis.get("checks_performed", []),
            "findings": len(findings),
            "rulebooks": [book.summary() for book in load_rulebooks().values()
                          if any(r.check == "fire_safety" for r in book.rules.values())],
        }

        logger.info(f"Fire safety check completed with {len(findings)} findings")
        return findings
    
    def _determine_check_types(
        self,
        submission: Submission,
        profile: Dict[str, Any]
    ) -> List[str]:
        """Determine which checks to run based on submission"""
        check_types = []
        
        # Always run basic checks
        check_types.append("general_compliance")
        
        # Fire safety for CAD files (always run for DWG/DXF/IFC) or multi-story buildings
        building = profile.get("building", {})
        has_cad_files = any(
            f.filename.lower().endswith(('.dwg', '.dxf', '.ifc'))
            for f in submission.files if not f.is_deleted
        )
        
        if has_cad_files or building.get("floors", 0) > 1:
            check_types.append("fire_safety")
        
        # Accessibility checks
        check_types.append("accessibility")
        
        # Check based on building type from profile
        building_type = building.get("type", "") or profile.get("building_type", "unknown")
        
        if building_type in ["residential", "apartment", "multifamily"]:
            check_types.append("residential_code")
        elif building_type in ["commercial", "office", "retail"]:
            check_types.append("commercial_code")
        
        # System-specific checks
        systems = profile.get("systems", {})
        if systems.get("electrical"):
            check_types.append("electrical_code")
        if systems.get("plumbing"):
            check_types.append("plumbing_code")
        if systems.get("hvac"):
            check_types.append("mechanical_code")
        
        return list(set(check_types))  # Remove duplicates
    
    def _build_check_query(self, check_type: str, profile: Dict[str, Any]) -> str:
        """Build search query for knowledge base retrieval"""
        
        building = profile.get("building", {})
        building_type = building.get("type", "building")
        floors = building.get("floors", 0)
        area = building.get("area", 0)
        
        queries = {
            "fire_safety": (
                f"Fire safety requirements for {floors}-story {building_type} with {area}m² area. "
                f"Fire resistance ratings REI EI requirements for structural elements walls floors. "
                f"Legenda rezistenta la foc color codes fire compartmentation. "
                f"Means of egress escape routes stairways fire separation distances. "
                f"Sprinkler systems smoke detection fire alarm requirements."
            ),
            "accessibility": (
                f"Accessibility requirements barrier-free design for {building_type}. "
                f"ADA compliance wheelchair access ramps elevators. "
                f"Door widths corridor widths accessible bathrooms parking spaces."
            ),
            "general_compliance": (
                f"Building code requirements for {floors}-story {building_type}. "
                f"General structural safety standards construction requirements. "
                f"Floor height ceiling height room dimensions ventilation lighting."
            ),
            "residential_code": (
                f"Residential building code requirements IRC standards for {building_type}. "
                f"Room sizes kitchen requirements bathroom requirements bedroom dimensions. "
                f"Natural light ventilation requirements residential occupancy."
            ),
            "commercial_code": (
                f"Commercial building code requirements IBC standards for {building_type}. "
                f"Occupancy classification assembly spaces commercial use requirements. "
                f"Restroom requirements commercial kitchen requirements."
            ),
            "electrical_code": (
                f"Electrical code requirements NEC standards for {building_type}. "
                f"Electrical service capacity circuit requirements outlet spacing. "
                f"Emergency lighting exit signs electrical safety."
            ),
            "plumbing_code": (
                f"Plumbing code requirements for {building_type}. "
                f"Water supply drainage requirements fixture requirements. "
                f"Pipe sizing backflow prevention plumbing fixtures."
            ),
            "mechanical_code": (
                f"HVAC mechanical code requirements for {building_type}. "
                f"Heating cooling ventilation requirements air quality. "
                f"Ductwork requirements mechanical equipment sizing."
            )
        }
        
        return queries.get(check_type, f"{check_type} requirements for {building_type}")
    
    def _get_category_for_check(self, check_type: str) -> Optional[str]:
        """Map check type to knowledge base category"""
        
        category_map = {
            "fire_safety": "fire_safety",
            "accessibility": "accessibility",
            "general_compliance": "building_code",
            "residential_code": "building_code",
            "commercial_code": "building_code",
            "electrical_code": "electrical",
            "plumbing_code": "plumbing",
            "mechanical_code": "mechanical"
        }
        
        return category_map.get(check_type)
    
    def get_findings(
        self,
        submission_id: UUID,
        analysis_run_id: Optional[UUID] = None,
        severity: Optional[str] = None,
        status: Optional[str] = None
    ) -> List[Finding]:
        """Get findings for a submission"""
        
        # Get all analysis runs for this submission if no specific run provided
        if analysis_run_id:
            # The run must belong to this submission: the caller's access was
            # checked against submission_id, not against the run.
            query = self.db.query(Finding).join(
                AnalysisRun, Finding.analysis_run_id == AnalysisRun.id
            ).filter(
                Finding.analysis_run_id == analysis_run_id,
                AnalysisRun.submission_id == submission_id
            )
        else:
            # Get findings from all runs for this submission
            run_ids = self.db.query(AnalysisRun.id).filter(
                AnalysisRun.submission_id == submission_id
            ).all()
            run_id_list = [r[0] for r in run_ids]
            query = self.db.query(Finding).filter(
                Finding.analysis_run_id.in_(run_id_list)
            )
        
        if severity:
            query = query.filter(Finding.severity == severity)
        
        if status:
            query = query.filter(Finding.status == status)
        
        return query.order_by(
            Finding.severity.desc(),
            Finding.created_at.desc()
        ).all()
    
    def get_analysis_runs(
        self,
        submission_id: UUID,
        limit: int = 10
    ) -> List[AnalysisRun]:
        """Get analysis runs for a submission"""
        
        return self.db.query(AnalysisRun).filter(
            AnalysisRun.submission_id == submission_id
        ).order_by(
            AnalysisRun.created_at.desc()
        ).limit(limit).all()
