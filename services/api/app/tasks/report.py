"""
Report Generation Tasks - Background tasks for generating PDF reports
"""
from io import BytesIO
from uuid import UUID

from celery.utils.log import get_task_logger
from sqlalchemy.orm import Session

from app.core.celery_app import celery_app
from app.core.database import SessionLocal
from app.models import AnalysisRun, AnalysisRunStatus
from app.services.report import ReportService
from app.services.storage import StorageService

logger = get_task_logger(__name__)


def report_storage_key(org_id, analysis_run_id) -> str:
    """Where a run's generated PDF lives in object storage (one per run, overwritten on regenerate)."""
    return f"orgs/{org_id}/reports/analysis_{analysis_run_id}.pdf"


@celery_app.task(name="generate_compliance_report", bind=True, max_retries=3)
def generate_compliance_report(
    self,
    analysis_run_id: str,
    org_id: str,
    report_options: dict = None
):
    """
    Generate a compliance report PDF and store it in object storage.

    IDs are passed as strings (Celery serializes to JSON). The org check is
    repeated here because tasks trust nothing but their arguments.
    """
    db: Session = SessionLocal()
    try:
        run_id, org_uuid = UUID(analysis_run_id), UUID(org_id)
        logger.info(f"Generating report for analysis run {run_id}")

        report_service = ReportService(db)
        # Raises ValueError if the run is missing or belongs to another organization
        analysis_run = report_service._get_analysis_run(run_id, org_uuid)
        if analysis_run.status != AnalysisRunStatus.COMPLETED:
            raise ValueError(f"Analysis run {run_id} is not completed (status: {analysis_run.status.value})")

        pdf_bytes = report_service.generate_compliance_report(
            analysis_run_id=run_id,
            org_id=org_uuid,
            options=report_options or {}
        )

        storage_service = StorageService()
        file_key = report_storage_key(org_uuid, run_id)
        storage_service.client.put_object(
            storage_service.bucket_name,
            file_key,
            data=BytesIO(pdf_bytes),
            length=len(pdf_bytes),
            content_type="application/pdf",
        )
        logger.info(f"Report stored: {file_key} ({len(pdf_bytes)} bytes)")

        return {
            "analysis_run_id": str(run_id),
            "org_id": str(org_uuid),
            "file_key": file_key,
            "download_url": f"/api/v1/reports/{run_id}/download",
            "size": len(pdf_bytes),
            "status": "completed",
        }

    except ValueError:
        # Bad input will not get better on retry
        logger.error(f"Report for {analysis_run_id} rejected", exc_info=True)
        raise
    except Exception as e:
        logger.error(f"Error generating report: {str(e)}", exc_info=True)
        raise self.retry(exc=e, countdown=60 * (2 ** self.request.retries))
    finally:
        db.close()


@celery_app.task(name="generate_batch_reports")
def generate_batch_reports(
    analysis_run_ids: list,
    org_id: str,
    report_options: dict = None
):
    """Queue one report task per analysis run; returns the task id for each."""
    results = {}
    for analysis_run_id in analysis_run_ids:
        try:
            result = generate_compliance_report.delay(
                analysis_run_id=str(analysis_run_id),
                org_id=str(org_id),
                report_options=report_options
            )
            results[str(analysis_run_id)] = {"task_id": result.id, "status": "queued"}
        except Exception as e:
            logger.error(f"Error queuing report for analysis {analysis_run_id}: {str(e)}")
            results[str(analysis_run_id)] = {"status": "error", "error": str(e)}
    return results
