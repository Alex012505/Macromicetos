"""Complete taxon forms and catalogue exports."""
import csv
import io
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from Security import get_optional_user, require_writer
from database.Base import get_db
from models.TaxonRef import TaxonRef
from models.UserWeb import UserWeb
from routers.application.common import find, mutation
from schemas.bundles import TaxonBundle
from schemas.taxon_schema import TaxonRefInput
from services.application import (
    complete, save_taxon, taxon_occurrence_details, taxa_page,
)

router = APIRouter(tags=["taxa"])


@router.get("/taxa")
def taxa(request: Request, search: str = "", limit: int = Query(200, ge=1, le=2000),
         offset: int = Query(0, ge=0), db: Session = Depends(get_db),
         user=Depends(get_optional_user)):
    return taxa_page(db, search, limit, offset, user, str(request.base_url))


@router.get("/taxa/export")
def taxa_export(db: Session = Depends(get_db)):
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["taxon_id", "scientific_name", "taxon_rank", "family", "genus"])
    for row in db.scalars(select(TaxonRef).order_by(TaxonRef.scientific_name)).all():
        safe_name = "'" + row.scientific_name if row.scientific_name.lstrip().startswith(("=", "+", "-", "@")) else row.scientific_name
        writer.writerow([row.taxon_id, safe_name, row.taxon_rank, row.family, row.genus])
    return Response("\ufeff" + output.getvalue(), media_type="text/csv", headers={"Content-Disposition": 'attachment; filename="taxa.csv"'})


@router.get("/taxa/{taxon_id}")
def taxon(taxon_id: uuid.UUID, request: Request, db: Session = Depends(get_db), user=Depends(get_optional_user)):
    return complete(db, "taxon_ref", find(db, TaxonRef, taxon_id), user, str(request.base_url))


@router.get("/taxa/{taxon_id}/occurrences")
def taxon_occurrences(taxon_id: uuid.UUID, request: Request, db: Session = Depends(get_db),
                      user=Depends(get_optional_user)):
    find(db, TaxonRef, taxon_id)
    return taxon_occurrence_details(db, taxon_id, user, str(request.base_url))


@router.post("/taxa", status_code=201)
def create_taxon(body: TaxonRefInput, request: Request, db: Session = Depends(get_db), user: UserWeb = Depends(require_writer)):
    bundle = TaxonBundle(taxon={**body.model_dump(by_alias=True), "taxon_id": uuid.uuid4()})
    with mutation(db):
        row = save_taxon(db, bundle, user)
    return complete(db, "taxon_ref", row, user, str(request.base_url))


@router.put("/taxon-bundles/{taxon_id}")
def put_taxon(taxon_id: uuid.UUID, body: TaxonBundle, request: Request,
              db: Session = Depends(get_db), user: UserWeb = Depends(require_writer)):
    if taxon_id != body.taxon.taxon_id:
        raise HTTPException(422, "El ID de la ruta y el de la ficha no coinciden.")
    with mutation(db):
        row = save_taxon(db, body, user)
    return complete(db, "taxon_ref", row, user, str(request.base_url))
