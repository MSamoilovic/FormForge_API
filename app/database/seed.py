"""
Seed script for the FormForge API.
Populates the database with test data for development.
"""

import asyncio
import logging
from datetime import timedelta

from sqlalchemy import delete, func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.time import utcnow
from app.domain.entities.form import Form
from app.domain.entities.submission import Submission
from app.infrastructure.database.session import SessionLocal

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


async def clear_data(db: AsyncSession):
    """Delete all existing data from the database."""
    logger.info("🗑️  Deleting existing data...")
    await db.execute(delete(Submission))
    await db.execute(delete(Form))
    await db.commit()
    logger.info("✅ Data deleted")


async def seed_forms(db: AsyncSession):
    """Create test forms."""
    logger.info("📝 Creating test forms...")

    forms = [
        Form(
            id=1,
            name="Kontakt Forma",
            description="Jednostavna kontakt forma za korisnike",
            fields=[
                {
                    "id": "ime",
                    "type": "text",
                    "label": "Ime i Prezime",
                    "required": True,
                    "placeholder": "Unesite vaše ime i prezime",
                },
                {
                    "id": "email",
                    "type": "email",
                    "label": "Email Adresa",
                    "required": True,
                    "placeholder": "vas@email.com",
                },
                {
                    "id": "poruka",
                    "type": "textArea",
                    "label": "Poruka",
                    "required": True,
                    "placeholder": "Vaša poruka...",
                },
            ],
            rules=[],
            theme={
                "primaryColor": "#3B82F6",
                "backgroundColor": "#F3F4F6",
                "fontFamily": "Inter, sans-serif",
            },
        ),
        Form(
            id=2,
            name="Registraciona Forma",
            description="Forma za registraciju korisnika sa naprednim poljima",
            fields=[
                {
                    "id": "korisnicko_ime",
                    "type": "text",
                    "label": "Korisničko Ime",
                    "required": True,
                    "minLength": 3,
                    "maxLength": 20,
                },
                {"id": "email", "type": "email", "label": "Email", "required": True},
                {
                    "id": "lozinka",
                    "type": "password",
                    "label": "Lozinka",
                    "required": True,
                    "minLength": 8,
                },
                {
                    "id": "datum_rodjenja",
                    "type": "date",
                    "label": "Datum Rođenja",
                    "required": False,
                },
                {
                    "id": "drzava",
                    "type": "select",
                    "label": "Država",
                    "required": True,
                    "options": [
                        {"value": "rs", "label": "Srbija"},
                        {"value": "hr", "label": "Hrvatska"},
                        {"value": "ba", "label": "Bosna i Hercegovina"},
                        {"value": "me", "label": "Crna Gora"},
                    ],
                },
                {
                    "id": "saglasnost",
                    "type": "checkbox",
                    "label": "Slažem se sa uslovima korišćenja",
                    "required": True,
                },
            ],
            rules=[],
            theme={
                "primaryColor": "#10B981",
                "backgroundColor": "#FFFFFF",
                "fontFamily": "Roboto, sans-serif",
            },
        ),
        Form(
            id=3,
            name="Anketa o Zadovoljstvu",
            description="Anketa za prikupljanje feedback-a od korisnika",
            fields=[
                {
                    "id": "ocena",
                    "type": "number",
                    "label": "Ocena (1-5)",
                    "required": True,
                    "min": 1,
                    "max": 5,
                },
                {
                    "id": "komentar",
                    "type": "textArea",
                    "label": "Komentar",
                    "required": False,
                    "placeholder": "Podelite vaše mišljenje sa nama...",
                },
                {
                    "id": "preporuka",
                    "type": "radio",
                    "label": "Da li biste nas preporučili drugima?",
                    "required": True,
                    "options": [
                        {"value": "da", "label": "Da"},
                        {"value": "ne", "label": "Ne"},
                        {"value": "mozda", "label": "Možda"},
                    ],
                },
            ],
            rules=[],
            theme={
                "primaryColor": "#F59E0B",
                "backgroundColor": "#FEF3C7",
                "fontFamily": "Poppins, sans-serif",
            },
        ),
        Form(
            id=4,
            name="Forma sa Pravilima",
            description="Demo forma sa conditional logic - različita polja za fizičko i pravno lice",
            fields=[
                {
                    "id": "tip_lica",
                    "type": "radio",
                    "label": "Tip Korisnika",
                    "required": True,
                    "options": [
                        {"value": "fizicko", "label": "Fizičko lice"},
                        {"value": "pravno", "label": "Pravno lice"},
                    ],
                },
                {
                    "id": "ime_prezime",
                    "type": "text",
                    "label": "Ime i Prezime",
                    "required": True,
                    "visible": True,
                },
                {
                    "id": "jmbg",
                    "type": "text",
                    "label": "JMBG",
                    "required": False,
                    "visible": False,
                },
                {
                    "id": "naziv_firme",
                    "type": "text",
                    "label": "Naziv Firme",
                    "required": False,
                    "visible": False,
                },
                {
                    "id": "pib",
                    "type": "text",
                    "label": "PIB",
                    "required": False,
                    "visible": False,
                },
            ],
            rules=[
                {
                    "id": "rule-jmbg-show",
                    "description": "Prikazi JMBG za fizicko lice",
                    "conditionLogic": "and",
                    "conditions": [
                        {
                            "fieldId": "tip_lica",
                            "operator": "equals",
                            "value": "fizicko",
                        }
                    ],
                    "actions": [{"targetFieldId": "jmbg", "type": "show"}],
                },
                {
                    "id": "rule-naziv-firme-show",
                    "description": "Prikazi naziv firme za pravno lice",
                    "conditionLogic": "and",
                    "conditions": [
                        {"fieldId": "tip_lica", "operator": "equals", "value": "pravno"}
                    ],
                    "actions": [{"targetFieldId": "naziv_firme", "type": "show"}],
                },
                {
                    "id": "rule-pib-show",
                    "description": "Prikazi PIB za pravno lice",
                    "conditionLogic": "and",
                    "conditions": [
                        {"fieldId": "tip_lica", "operator": "equals", "value": "pravno"}
                    ],
                    "actions": [{"targetFieldId": "pib", "type": "show"}],
                },
            ],
            theme={
                "primaryColor": "#8B5CF6",
                "backgroundColor": "#F5F3FF",
                "fontFamily": "Inter, sans-serif",
            },
        ),
        Form(
            id=5,
            name="Event Registracija",
            description="Forma za prijavu na događaj",
            fields=[
                {"id": "ime", "type": "text", "label": "Ime", "required": True},
                {"id": "prezime", "type": "text", "label": "Prezime", "required": True},
                {"id": "email", "type": "email", "label": "Email", "required": True},
                {
                    "id": "telefon",
                    "type": "phone",
                    "label": "Telefon",
                    "required": False,
                },
                {
                    "id": "broj_gostiju",
                    "type": "number",
                    "label": "Broj Gostiju",
                    "required": True,
                    "min": 1,
                    "max": 5,
                    "default": 1,
                },
                {
                    "id": "dijeta",
                    "type": "checkbox",
                    "label": "Imam posebne dijetetske zahteve",
                    "required": False,
                },
                {
                    "id": "dijeta_opis",
                    "type": "textArea",
                    "label": "Opišite dijetetske zahteve",
                    "required": False,
                    "visible": False,
                },
            ],
            rules=[
                {
                    "id": "rule-dijeta-opis-show",
                    "description": "Prikazi opis dijete ako je dijeta cekirana",
                    "conditionLogic": "and",
                    "conditions": [
                        {"fieldId": "dijeta", "operator": "equals", "value": True}
                    ],
                    "actions": [{"targetFieldId": "dijeta_opis", "type": "show"}],
                }
            ],
            theme={
                "primaryColor": "#EF4444",
                "backgroundColor": "#FEE2E2",
                "fontFamily": "Montserrat, sans-serif",
            },
        ),
    ]

    db.add_all(forms)
    await db.commit()
    logger.info(f"✅ Created {len(forms)} forms")


async def seed_submissions(db: AsyncSession):
    """Create test submissions."""
    logger.info("📨 Creating test submissions...")

    now = utcnow()

    submissions = [
        # Submissions for the contact form (id=1)
        Submission(
            form_id=1,
            submitted_at=now - timedelta(hours=2),
            data={
                "ime": "Marko Marković",
                "email": "marko.markovic@example.com",
                "poruka": "Pozdrav! Zanima me više informacija o vašim uslugama.",
            },
        ),
        Submission(
            form_id=1,
            submitted_at=now - timedelta(hours=5),
            data={
                "ime": "Ana Anić",
                "email": "ana.anic@example.com",
                "poruka": "Odličan proizvod! Sve pohvale timu.",
            },
        ),
        Submission(
            form_id=1,
            submitted_at=now - timedelta(days=1),
            data={
                "ime": "Petar Petrović",
                "email": "petar.petrovic@example.com",
                "poruka": "Imam tehničko pitanje. Kako mogu da kontaktiram podršku?",
            },
        ),
        # Submissions for the registration form (id=2)
        Submission(
            form_id=2,
            submitted_at=now - timedelta(hours=1),
            data={
                "korisnicko_ime": "marko123",
                "email": "marko123@example.com",
                "lozinka": "********",
                "datum_rodjenja": "1995-03-15",
                "drzava": "rs",
                "saglasnost": True,
            },
        ),
        Submission(
            form_id=2,
            submitted_at=now - timedelta(hours=3),
            data={
                "korisnicko_ime": "jelena_j",
                "email": "jelena@example.com",
                "lozinka": "********",
                "datum_rodjenja": "1990-07-22",
                "drzava": "hr",
                "saglasnost": True,
            },
        ),
        # Submissions for the survey (id=3)
        Submission(
            form_id=3,
            submitted_at=now - timedelta(minutes=30),
            data={
                "ocena": 5,
                "komentar": "Odličan servis, brza dostava!",
                "preporuka": "da",
            },
        ),
        Submission(
            form_id=3,
            submitted_at=now - timedelta(hours=2),
            data={
                "ocena": 4,
                "komentar": "Dobro, ali može i bolje.",
                "preporuka": "mozda",
            },
        ),
        Submission(
            form_id=3,
            submitted_at=now - timedelta(hours=4),
            data={"ocena": 3, "komentar": "", "preporuka": "ne"},
        ),
        Submission(
            form_id=3,
            submitted_at=now - timedelta(days=1),
            data={
                "ocena": 5,
                "komentar": "Najbolji proizvod koji sam probao!",
                "preporuka": "da",
            },
        ),
        # Submissions for the form with rules (id=4)
        Submission(
            form_id=4,
            submitted_at=now - timedelta(hours=1),
            data={
                "tip_lica": "fizicko",
                "ime_prezime": "Milan Milić",
                "jmbg": "1234567890123",
            },
        ),
        Submission(
            form_id=4,
            submitted_at=now - timedelta(hours=6),
            data={
                "tip_lica": "pravno",
                "ime_prezime": "Tech Solutions DOO",
                "naziv_firme": "Tech Solutions",
                "pib": "123456789",
            },
        ),
        # Submissions for the event registration (id=5)
        Submission(
            form_id=5,
            submitted_at=now - timedelta(minutes=15),
            data={
                "ime": "Stefan",
                "prezime": "Stefanović",
                "email": "stefan@example.com",
                "telefon": "+381641234567",
                "broj_gostiju": 2,
                "dijeta": False,
            },
        ),
        Submission(
            form_id=5,
            submitted_at=now - timedelta(hours=1),
            data={
                "ime": "Ivana",
                "prezime": "Ivanović",
                "email": "ivana@example.com",
                "telefon": "+381691234567",
                "broj_gostiju": 1,
                "dijeta": True,
                "dijeta_opis": "Vegetarijanska ishrana, bez glutena",
            },
        ),
        Submission(
            form_id=5,
            submitted_at=now - timedelta(hours=3),
            data={
                "ime": "Nikola",
                "prezime": "Nikolić",
                "email": "nikola@example.com",
                "telefon": "",
                "broj_gostiju": 3,
                "dijeta": False,
            },
        ),
    ]

    db.add_all(submissions)
    await db.commit()
    logger.info(f"✅ Created {len(submissions)} submissions")


async def _count(db: AsyncSession, model) -> int:
    return (await db.execute(select(func.count()).select_from(model))).scalar_one()


async def reset_sequences(db: AsyncSession):
    """
    Forms are inserted with explicit IDs, so the Postgres sequence stays
    behind them. Move the sequences to MAX(id) so the next INSERT doesn't fail.
    """
    for table in ("forms", "submissions"):
        await db.execute(
            text(
                f"SELECT setval(pg_get_serial_sequence('{table}', 'id'), "
                f"COALESCE((SELECT MAX(id) FROM {table}), 0) + 1, false)"
            )
        )
    await db.commit()


async def _run_seed(clear: bool) -> None:
    logger.info("🌱 Starting seed...")

    async with SessionLocal() as db:
        try:
            if clear:
                await clear_data(db)
            elif await _count(db, Form) > 0:
                logger.warning(
                    "⚠️  The database already contains forms; the seed uses fixed IDs (1-5) "
                    "and would fail on duplicates. Run `uv run seed --clear`."
                )
                return

            await seed_forms(db)
            await seed_submissions(db)
            await reset_sequences(db)

            # Show statistics
            forms_count = await _count(db, Form)
            submissions_count = await _count(db, Submission)

            logger.info("=" * 60)
            logger.info("🎉 Seed completed successfully!")
            logger.info("📊 Statistics:")
            logger.info(f"   - Forms: {forms_count}")
            logger.info(f"   - Submissions: {submissions_count}")
            logger.info("=" * 60)

        except Exception as e:
            logger.error(f"❌ Error during seed: {e!s}")
            await db.rollback()
            raise


def run_seed(clear: bool = False):
    """
    Run the seed process (synchronous entry point for CLI scripts).

    Args:
        clear: If True, delete all existing data before seeding
    """
    asyncio.run(_run_seed(clear))


if __name__ == "__main__":
    import sys

    # Accept the --clear flag
    clear = "--clear" in sys.argv

    run_seed(clear=clear)
