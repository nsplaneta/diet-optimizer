# app/main.py
from fastapi import FastAPI, Depends, HTTPException
from sqlalchemy.orm import Session

from .db import SessionLocal, engine, Base
from . import models, schemas
from .optimizer import optimize_shake

Base.metadata.create_all(bind=engine)

app = FastAPI(title="Diet Optimizer")


# -------------------------
# Hidden constants (weights)
# -------------------------
DEFAULT_WEIGHTS = {
    "w_kcal": 90.0,
    "w_protein": 120.0,
    "w_carbs": 20.0,
    "w_fat": 50.0,
}


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@app.get("/")
def root():
    return {"status": "ok"}


# -------------------------
# INGREDIENTS
# -------------------------
@app.post("/ingredients", response_model=schemas.IngredientOut)
def create_ingredient(payload: schemas.IngredientCreate, db: Session = Depends(get_db)):
    name = (payload.name or "").strip()
    if not name:
        raise HTTPException(status_code=400, detail="Name cannot be empty")

    existing = db.query(models.Ingredient).filter(models.Ingredient.name == name).first()
    if existing:
        raise HTTPException(status_code=400, detail="Ingredient already exists")

    ing = models.Ingredient(
        name=name,
        kcal_per_g=float(payload.kcal_per_g),
        protein_per_g=float(payload.protein_per_g),
        carbs_per_g=float(payload.carbs_per_g),
        fat_per_g=float(payload.fat_per_g),
    )
    db.add(ing)
    db.commit()
    db.refresh(ing)
    return ing


@app.get("/ingredients", response_model=list[schemas.IngredientOut])
def list_ingredients(db: Session = Depends(get_db)):
    return db.query(models.Ingredient).order_by(models.Ingredient.name.asc()).all()


@app.get("/ingredients/{ingredient_id}", response_model=schemas.IngredientOut)
def get_ingredient(ingredient_id: int, db: Session = Depends(get_db)):
    ing = db.query(models.Ingredient).filter(models.Ingredient.id == ingredient_id).first()
    if not ing:
        raise HTTPException(status_code=404, detail="Ingredient not found")
    return ing


@app.put("/ingredients/{ingredient_id}", response_model=schemas.IngredientOut)
def update_ingredient(ingredient_id: int, payload: schemas.IngredientUpdate, db: Session = Depends(get_db)):
    ing = db.query(models.Ingredient).filter(models.Ingredient.id == ingredient_id).first()
    if not ing:
        raise HTTPException(status_code=404, detail="Ingredient not found")

    if payload.name is not None:
        new_name = payload.name.strip()
        if not new_name:
            raise HTTPException(status_code=400, detail="Name cannot be empty")
        dup = (
            db.query(models.Ingredient)
            .filter(models.Ingredient.name == new_name, models.Ingredient.id != ingredient_id)
            .first()
        )
        if dup:
            raise HTTPException(status_code=400, detail="Another ingredient with this name already exists")
        ing.name = new_name

    if payload.kcal_per_g is not None:
        ing.kcal_per_g = float(payload.kcal_per_g)
    if payload.protein_per_g is not None:
        ing.protein_per_g = float(payload.protein_per_g)
    if payload.carbs_per_g is not None:
        ing.carbs_per_g = float(payload.carbs_per_g)
    if payload.fat_per_g is not None:
        ing.fat_per_g = float(payload.fat_per_g)

    db.commit()
    db.refresh(ing)
    return ing


@app.delete("/ingredients/{ingredient_id}")
def delete_ingredient(ingredient_id: int, db: Session = Depends(get_db)):
    ing = db.query(models.Ingredient).filter(models.Ingredient.id == ingredient_id).first()
    if not ing:
        raise HTTPException(status_code=404, detail="Ingredient not found")

    used = (
        db.query(models.OptimizedMealItem)
        .filter(models.OptimizedMealItem.ingredient_id == ingredient_id)
        .first()
    )
    if used:
        raise HTTPException(status_code=400, detail="Ingredient is used by one or more optimized meals. Delete them first.")

    db.delete(ing)
    db.commit()
    return {"status": "deleted", "id": ingredient_id}


# -------------------------
# MEALS (NO ITEMS)
# -------------------------
@app.post("/meals")
def create_meal(payload: schemas.MealCreate, db: Session = Depends(get_db)):
    name = (payload.name or "").strip()
    if not name:
        raise HTTPException(status_code=400, detail="Name cannot be empty")

    meal = models.Meal(
        name=name,
        day_type=payload.day_type,
        target_kcal=float(payload.target_kcal),
        target_protein=float(payload.target_protein),
        target_carbs=float(payload.target_carbs),
        target_fat=float(payload.target_fat),
    )
    db.add(meal)
    db.commit()
    db.refresh(meal)
    return {"id": meal.id, "name": meal.name, "day_type": meal.day_type}


@app.get("/meals")
def list_meals(db: Session = Depends(get_db)):
    meals = db.query(models.Meal).order_by(models.Meal.name.asc()).all()
    return [
        {
            "id": m.id,
            "name": m.name,
            "day_type": m.day_type,
            "targets": {
                "kcal": m.target_kcal,
                "protein": m.target_protein,
                "carbs": m.target_carbs,
                "fat": m.target_fat,
            },
        }
        for m in meals
    ]


@app.get("/meals/{meal_id}")
def get_meal(meal_id: int, db: Session = Depends(get_db)):
    meal = db.query(models.Meal).filter(models.Meal.id == meal_id).first()
    if not meal:
        raise HTTPException(status_code=404, detail="Meal not found")

    return {
        "id": meal.id,
        "name": meal.name,
        "day_type": meal.day_type,
        "targets": {
            "kcal": meal.target_kcal,
            "protein": meal.target_protein,
            "carbs": meal.target_carbs,
            "fat": meal.target_fat,
        },
    }


@app.put("/meals/{meal_id}")
def update_meal(meal_id: int, payload: schemas.MealUpdate, db: Session = Depends(get_db)):
    meal = db.query(models.Meal).filter(models.Meal.id == meal_id).first()
    if not meal:
        raise HTTPException(status_code=404, detail="Meal not found")

    if payload.name is not None:
        new_name = payload.name.strip()
        if not new_name:
            raise HTTPException(status_code=400, detail="Name cannot be empty")
        meal.name = new_name

    if payload.day_type is not None:
        meal.day_type = payload.day_type

    if payload.target_kcal is not None:
        meal.target_kcal = float(payload.target_kcal)
    if payload.target_protein is not None:
        meal.target_protein = float(payload.target_protein)
    if payload.target_carbs is not None:
        meal.target_carbs = float(payload.target_carbs)
    if payload.target_fat is not None:
        meal.target_fat = float(payload.target_fat)

    db.commit()
    return {"status": "updated"}


@app.delete("/meals/{meal_id}")
def delete_meal(meal_id: int, db: Session = Depends(get_db)):
    meal = db.query(models.Meal).filter(models.Meal.id == meal_id).first()
    if not meal:
        raise HTTPException(status_code=404, detail="Meal not found")

    db.delete(meal)
    db.commit()
    return {"status": "deleted", "id": meal_id}


# -------------------------
# OPTIMIZE (MEAL + ITEMS IN BODY)
# -------------------------
@app.post("/meals/{meal_id}/optimize", response_model=schemas.OptimizeResult)
def optimize(meal_id: int, req: schemas.OptimizeRequest, db: Session = Depends(get_db)):
    meal = db.query(models.Meal).filter(models.Meal.id == meal_id).first()
    if not meal:
        raise HTTPException(status_code=404, detail="Meal not found")

    if not req.items:
        raise HTTPException(status_code=400, detail="No items provided for optimization")

    merged: dict[int, dict] = {}
    for it in req.items:
        ing_id = int(it.ingredient_id)
        mn = float(it.min_g or 0.0)
        mx = float(it.max_g or 0.0)
        if mx < mn:
            mn, mx = mx, mn
        merged[ing_id] = {"min_g": mn, "max_g": mx}

    rows = []
    id_map = []
    name_map = []

    for ing_id, mm in merged.items():
        ing = db.query(models.Ingredient).filter(models.Ingredient.id == ing_id).first()
        if not ing:
            raise HTTPException(status_code=404, detail=f"Ingredient id {ing_id} not found")

        rows.append(
            {
                "kcal_per_g": ing.kcal_per_g,
                "protein_per_g": ing.protein_per_g,
                "carbs_per_g": ing.carbs_per_g,
                "fat_per_g": ing.fat_per_g,
                "min_g": mm["min_g"],
                "max_g": mm["max_g"],
            }
        )
        id_map.append(ing.id)
        name_map.append(ing.name)

    grams, tot = optimize_shake(
        rows,
        target={
            "kcal": meal.target_kcal,
            "protein": meal.target_protein,
            "carbs": meal.target_carbs,
            "fat": meal.target_fat,
        },
        weights={**DEFAULT_WEIGHTS, "gram_step": float(req.gram_step)},
    )

    def diff_pct(actual: float, target_val: float) -> float:
        if abs(target_val) < 1e-9:
            return 0.0
        return (actual - target_val) / target_val * 100.0

    result_items = [
        schemas.OptimizeResultItem(
            ingredient_id=id_map[i],
            ingredient_name=name_map[i],
            grams=float(grams[i]),
        )
        for i in range(len(grams))
    ]

    return schemas.OptimizeResult(
        meal_id=meal.id,
        meal_name=meal.name,
        grams=result_items,
        total_kcal=tot["kcal"],
        total_protein=tot["protein"],
        total_carbs=tot["carbs"],
        total_fat=tot["fat"],
        diff_kcal_pct=diff_pct(tot["kcal"], meal.target_kcal),
        diff_protein_pct=diff_pct(tot["protein"], meal.target_protein),
        diff_carbs_pct=diff_pct(tot["carbs"], meal.target_carbs),
        diff_fat_pct=diff_pct(tot["fat"], meal.target_fat),
    )


# -------------------------
# OPTIMIZED MEALS
# -------------------------
@app.post("/optimized-meals", response_model=schemas.OptimizedMealOut)
def create_optimized_meal(payload: schemas.OptimizedMealCreate, db: Session = Depends(get_db)):
    meal = db.query(models.Meal).filter(models.Meal.id == int(payload.meal_id)).first()
    if not meal:
        raise HTTPException(status_code=404, detail="Meal not found")

    if not payload.items:
        raise HTTPException(status_code=400, detail="No items provided for optimization")

    req = schemas.OptimizeRequest(gram_step=payload.gram_step, items=payload.items)
    opt = optimize(meal.id, req, db)

    name = (payload.name or "").strip()
    if not name:
        name = f"{meal.name} (optimized)"

    opt_meal = models.OptimizedMeal(
        meal_id=meal.id,
        name=name,
        day_type=meal.day_type,
        gram_step=float(payload.gram_step),
        total_kcal=float(opt.total_kcal),
        total_protein=float(opt.total_protein),
        total_carbs=float(opt.total_carbs),
        total_fat=float(opt.total_fat),
    )
    db.add(opt_meal)
    db.flush()

    merged_constraints: dict[int, dict] = {}
    for it in payload.items:
        ing_id = int(it.ingredient_id)
        mn = float(it.min_g or 0.0)
        mx = float(it.max_g or 0.0)
        if mx < mn:
            mn, mx = mx, mn
        merged_constraints[ing_id] = {"min_g": mn, "max_g": mx}

    grams_by_id = {int(x.ingredient_id): float(x.grams) for x in opt.grams}

    for ing_id, mm in merged_constraints.items():
        ing = db.query(models.Ingredient).filter(models.Ingredient.id == ing_id).first()
        if not ing:
            raise HTTPException(status_code=404, detail=f"Ingredient id {ing_id} not found")

        db.add(
            models.OptimizedMealItem(
                optimized_meal_id=opt_meal.id,
                ingredient_id=ing_id,
                min_g=mm["min_g"],
                max_g=mm["max_g"],
                grams=float(grams_by_id.get(ing_id, 0.0)),
            )
        )

    db.commit()
    db.refresh(opt_meal)

    items = (
        db.query(models.OptimizedMealItem)
        .filter(models.OptimizedMealItem.optimized_meal_id == opt_meal.id)
        .all()
    )

    return schemas.OptimizedMealOut(
        id=opt_meal.id,
        meal_id=meal.id,
        base_meal_name=meal.name,
        name=opt_meal.name,
        day_type=opt_meal.day_type,
        gram_step=opt_meal.gram_step,
        total_kcal=opt_meal.total_kcal,
        total_protein=opt_meal.total_protein,
        total_carbs=opt_meal.total_carbs,
        total_fat=opt_meal.total_fat,
        items=[
            schemas.OptimizedMealItemOut(
                ingredient_id=it.ingredient_id,
                ingredient_name=it.ingredient.name,
                min_g=it.min_g,
                max_g=it.max_g,
                grams=it.grams,
            )
            for it in items
        ],
    )


@app.get("/optimized-meals")
def list_optimized_meals(db: Session = Depends(get_db)):
    rows = db.query(models.OptimizedMeal).order_by(models.OptimizedMeal.id.desc()).all()
    out = []
    for r in rows:
        base = db.query(models.Meal).filter(models.Meal.id == r.meal_id).first()
        out.append(
            {
                "id": r.id,
                "name": r.name,
                "day_type": r.day_type,
                "meal_id": r.meal_id,
                "base_meal_name": base.name if base else "",
                "gram_step": r.gram_step,
                "totals": {
                    "kcal": r.total_kcal,
                    "protein": r.total_protein,
                    "carbs": r.total_carbs,
                    "fat": r.total_fat,
                },
            }
        )
    return out


@app.get("/optimized-meals/{opt_id}", response_model=schemas.OptimizedMealOut)
def get_optimized_meal(opt_id: int, db: Session = Depends(get_db)):
    om = db.query(models.OptimizedMeal).filter(models.OptimizedMeal.id == opt_id).first()
    if not om:
        raise HTTPException(status_code=404, detail="Optimized meal not found")

    meal = db.query(models.Meal).filter(models.Meal.id == om.meal_id).first()
    items = (
        db.query(models.OptimizedMealItem)
        .filter(models.OptimizedMealItem.optimized_meal_id == om.id)
        .all()
    )

    return schemas.OptimizedMealOut(
        id=om.id,
        meal_id=om.meal_id,
        base_meal_name=meal.name if meal else "",
        name=om.name,
        day_type=om.day_type,
        gram_step=om.gram_step,
        total_kcal=om.total_kcal,
        total_protein=om.total_protein,
        total_carbs=om.total_carbs,
        total_fat=om.total_fat,
        items=[
            schemas.OptimizedMealItemOut(
                ingredient_id=it.ingredient_id,
                ingredient_name=it.ingredient.name,
                min_g=it.min_g,
                max_g=it.max_g,
                grams=it.grams,
            )
            for it in items
        ],
    )


@app.put("/optimized-meals/{opt_id}", response_model=schemas.OptimizedMealOut)
def update_optimized_meal(opt_id: int, payload: schemas.OptimizedMealUpdate, db: Session = Depends(get_db)):
    om = db.query(models.OptimizedMeal).filter(models.OptimizedMeal.id == opt_id).first()
    if not om:
        raise HTTPException(status_code=404, detail="Optimized meal not found")

    new_name = (payload.name or "").strip()
    if not new_name:
        raise HTTPException(status_code=400, detail="Name cannot be empty")

    om.name = new_name
    db.commit()
    db.refresh(om)

    meal = db.query(models.Meal).filter(models.Meal.id == om.meal_id).first()
    items = (
        db.query(models.OptimizedMealItem)
        .filter(models.OptimizedMealItem.optimized_meal_id == om.id)
        .all()
    )

    return schemas.OptimizedMealOut(
        id=om.id,
        meal_id=om.meal_id,
        base_meal_name=meal.name if meal else "",
        name=om.name,
        day_type=om.day_type,
        gram_step=om.gram_step,
        total_kcal=om.total_kcal,
        total_protein=om.total_protein,
        total_carbs=om.total_carbs,
        total_fat=om.total_fat,
        items=[
            schemas.OptimizedMealItemOut(
                ingredient_id=it.ingredient_id,
                ingredient_name=it.ingredient.name,
                min_g=it.min_g,
                max_g=it.max_g,
                grams=it.grams,
            )
            for it in items
        ],
    )


@app.delete("/optimized-meals/{opt_id}")
def delete_optimized_meal(opt_id: int, db: Session = Depends(get_db)):
    om = db.query(models.OptimizedMeal).filter(models.OptimizedMeal.id == opt_id).first()
    if not om:
        raise HTTPException(status_code=404, detail="Optimized meal not found")

    db.delete(om)
    db.commit()
    return {"status": "deleted", "id": opt_id}