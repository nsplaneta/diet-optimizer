# app/schemas.py
from pydantic import BaseModel, Field
from typing import List, Literal, Optional


# -------------------------
# INGREDIENTS
# -------------------------
class IngredientCreate(BaseModel):
    name: str
    kcal_per_g: float
    protein_per_g: float
    carbs_per_g: float
    fat_per_g: float


class IngredientUpdate(BaseModel):
    name: str | None = None
    kcal_per_g: float | None = None
    protein_per_g: float | None = None
    carbs_per_g: float | None = None
    fat_per_g: float | None = None


class IngredientOut(IngredientCreate):
    id: int

    class Config:
        from_attributes = True


# -------------------------
# MEALS
# -------------------------
DayType = Literal["training", "rest"]


class MealCreate(BaseModel):
    name: str
    day_type: DayType = "training"

    target_kcal: float
    target_protein: float
    target_carbs: float
    target_fat: float


class MealUpdate(BaseModel):
    name: str | None = None
    day_type: DayType | None = None

    target_kcal: float | None = None
    target_protein: float | None = None
    target_carbs: float | None = None
    target_fat: float | None = None


class MealOut(BaseModel):
    id: int
    name: str
    day_type: DayType
    targets: dict

    class Config:
        from_attributes = True


# -------------------------
# OPTIMIZE (request/response)
# -------------------------
class OptimizeIngredient(BaseModel):
    ingredient_id: int
    min_g: float = 0.0
    max_g: float = 10000.0


class OptimizeRequest(BaseModel):
    gram_step: float = 1.0
    items: List[OptimizeIngredient] = Field(default_factory=list)


class OptimizeResultItem(BaseModel):
    ingredient_id: int
    ingredient_name: str
    grams: float


class OptimizeResult(BaseModel):
    meal_id: int
    meal_name: str
    grams: List[OptimizeResultItem]

    total_kcal: float
    total_protein: float
    total_carbs: float
    total_fat: float

    diff_kcal_pct: float
    diff_protein_pct: float
    diff_carbs_pct: float
    diff_fat_pct: float


# -------------------------
# OPTIMIZED MEALS (saved)
# -------------------------
class OptimizedMealCreate(BaseModel):
    meal_id: int
    name: Optional[str] = None
    gram_step: float = 1.0
    items: List[OptimizeIngredient] = Field(default_factory=list)


class OptimizedMealUpdate(BaseModel):
    name: str


class OptimizedMealItemOut(BaseModel):
    ingredient_id: int
    ingredient_name: str
    min_g: float
    max_g: float
    grams: float


class OptimizedMealOut(BaseModel):
    id: int
    meal_id: int
    base_meal_name: str
    name: str
    day_type: DayType
    gram_step: float

    total_kcal: float
    total_protein: float
    total_carbs: float
    total_fat: float

    items: List[OptimizedMealItemOut]