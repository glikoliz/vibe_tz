import logging
import httpx
from typing import Optional
from app.config import settings
from app.models import Issue

logger = logging.getLogger(__name__)


async def sync_issue_to_airtable(issue: Issue) -> Optional[str]:
    """
    Syncs a published Issue and all its related child tables (InfoReasons, Angles,
    Headlines, Risks) to Airtable.
    Returns the Airtable record URL if successful, otherwise None.
    """
    pat = settings.AIRTABLE_PAT
    base_id = settings.AIRTABLE_BASE_ID

    if not pat or not base_id:
        logger.warning(
            "Airtable credentials (AIRTABLE_PAT, AIRTABLE_BASE_ID) not set. Skipping sync."
        )
        return None

    headers = {"Authorization": f"Bearer {pat}", "Content-Type": "application/json"}

    async with httpx.AsyncClient() as client:
        try:
            # 1. Sync / check GEO
            # We assume a table named "GEOs" exists. We check if this Geo exists, or we just write it.
            geo_country = issue.geo.country
            # Let's search if GEO already exists or create it
            geo_airtable_id = None
            search_url = f"https://api.airtable.com/v0/{base_id}/GEOs"
            search_params = {"filterByFormula": f"{{Country}} = '{geo_country}'"}

            res = await client.get(
                search_url, headers=headers, params=search_params, timeout=10.0
            )
            if res.status_code == 200:
                records = res.json().get("records", [])
                if records:
                    geo_airtable_id = records[0]["id"]

            if not geo_airtable_id:
                # Create GEO record
                create_res = await client.post(
                    f"https://api.airtable.com/v0/{base_id}/GEOs",
                    headers=headers,
                    json={
                        "records": [
                            {
                                "fields": {
                                    "Country": geo_country,
                                    "Language": issue.geo.language,
                                }
                            }
                        ]
                    },
                    timeout=10.0,
                )
                if create_res.status_code == 200:
                    geo_airtable_id = create_res.json()["records"][0]["id"]
                else:
                    logger.error(f"Failed to create GEO in Airtable: {create_res.text}")
                    # Fallback to country string if relation is set to text, but we try using relation

            # 2. Create Issue record in "Issues" table
            issue_payload = {
                "records": [
                    {
                        "fields": {
                            "Period Start": issue.period_start,
                            "Period End": issue.period_end,
                            "Responsible Lead": issue.responsible_lead,
                            "Status": issue.status,
                            "GEOs": [geo_airtable_id] if geo_airtable_id else [],
                            "Issue ID": int(issue.id),
                        }
                    }
                ]
            }
            issue_res = await client.post(
                f"https://api.airtable.com/v0/{base_id}/Issues",
                headers=headers,
                json=issue_payload,
                timeout=10.0,
            )
            if issue_res.status_code != 200:
                logger.error(f"Failed to create Issue in Airtable: {issue_res.text}")
                return None

            issue_airtable_id = issue_res.json()["records"][0]["id"]

            # 3. Create InfoReasons
            for ir in issue.info_reasons:
                ir_payload = {
                    "records": [
                        {
                            "fields": {
                                "Title": ir.title,
                                "Source URL": ir.source_url or "",
                                "Source Type": ir.source_type,
                                "News Date": ir.news_date.strftime("%Y-%m-%d")
                                if ir.news_date
                                else "",
                                "Category": ir.category,
                                "Description": ir.description,
                                "Emotional Trigger": ir.emotional_trigger,
                                "Urgency": ir.urgency,
                                "Relevance Score": float(ir.relevance_score),
                                "Issues": [issue_airtable_id],
                            }
                        }
                    ]
                }
                ir_res = await client.post(
                    f"https://api.airtable.com/v0/{base_id}/Inforeasons",
                    headers=headers,
                    json=ir_payload,
                    timeout=10.0,
                )
                if ir_res.status_code != 200:
                    logger.error(
                        f"Failed to create Inforeason in Airtable: {ir_res.text}"
                    )
                    continue

                ir_airtable_id = ir_res.json()["records"][0]["id"]

                # 4. Create Risks
                for risk in ir.risks:
                    risk_payload = {
                        "records": [
                            {
                                "fields": {
                                    "Legal Risk": risk.legal_risk or "",
                                    "Platform Ban Risk": risk.platform_ban_risk or "",
                                    "Audience Negative Risk": risk.audience_negative_risk
                                    or "",
                                    "Reputation Risk": risk.reputation_risk or "",
                                    "Expiry Note": risk.expiry_note or "",
                                    "Inforeasons": [ir_airtable_id],
                                    "Issue ID": [issue_airtable_id],
                                }
                            }
                        ]
                    }
                    await client.post(
                        f"https://api.airtable.com/v0/{base_id}/Risks",
                        headers=headers,
                        json=risk_payload,
                        timeout=5.0,
                    )

                # 5. Create Angles
                for angle in ir.angles:
                    angle_payload = {
                        "records": [
                            {
                                "fields": {
                                    "Idea Number": int(angle.idea_number),
                                    "Formulation": angle.formulation,
                                    "Offer Connection": angle.offer_connection,
                                    "Target Pain": angle.target_pain,
                                    "Creative Type": angle.creative_type,
                                    "Test Priority": angle.test_priority,
                                    "Is Top 5": bool(angle.is_top5),
                                    "Top 5 Reasoning": angle.top5_reasoning or "",
                                    "Inforeasons": [ir_airtable_id],
                                    "Issue ID": [issue_airtable_id],
                                }
                            }
                        ]
                    }
                    angle_res = await client.post(
                        f"https://api.airtable.com/v0/{base_id}/Angles",
                        headers=headers,
                        json=angle_payload,
                        timeout=10.0,
                    )
                    if angle_res.status_code != 200:
                        logger.error(
                            f"Failed to create Angle in Airtable: {angle_res.text}"
                        )
                        continue

                    angle_airtable_id = angle_res.json()["records"][0]["id"]

                    # 6. Create Headlines
                    for headline in angle.headlines:
                        headline_payload = {
                            "records": [
                                {
                                    "fields": {
                                        "Text": headline.text,
                                        "Format": headline.format,
                                        "Char Length": int(headline.char_length),
                                        "Angles": [angle_airtable_id],
                                        "Issue ID": [issue_airtable_id],
                                    }
                                }
                            ]
                        }
                        await client.post(
                            f"https://api.airtable.com/v0/{base_id}/Headlines",
                            headers=headers,
                            json=headline_payload,
                            timeout=5.0,
                        )

            airtable_url = f"https://airtable.com/{base_id}"
            logger.info(
                f"Issue #{issue.id} successfully synced to Airtable: {airtable_url}"
            )
            return airtable_url

        except Exception as e:
            logger.error(f"Exception during Airtable sync: {str(e)}")
            return None
