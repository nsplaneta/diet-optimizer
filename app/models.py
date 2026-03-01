from sqlalchemy import Column, Integer, Float, String, ForeignKey, UniqueConstraint
from sqlalchemy.orm import relationship
from .db import Base


class Ingredient(Base):
    __tablename__ = "ingredients"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, unique=True, index=True, nullable=False)

    kcal_per_g = Column(Float, nullable=False)
    protein_per_g = Column(Float, nullable=False)
    carbs_per_g = Column(Float, nullable=False)
    fat_per_g = Column(Float, nullable=False)


class Meal(Base):
    """
    Meal = solo target macros + day_type.
    NON contiene ingredienti.
    """
    __tablename__ = "meals"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, index=True, nullable=False)

    # "training" | "rest"
    day_type = Column(String, nullable=False, default="training")

    target_kcal = Column(Float, nullable=False)
    target_protein = Column(Float, nullable=False)
    target_carbs = Column(Float, nullable=False)
    target_fat = Column(Float, nullable=False)

    optimized = relationship("OptimizedMeal", back_populates="meal", cascade="all, delete-orphan")


class OptimizedMeal(Base):
    """
    OptimizedMeal = risultato salvato dell'ottimizzazione per un Meal.
    Contiene ingredienti con vincoli + grams risultanti + totali.
    """
    __tablename__ = "optimized_meals"

    id = Column(Integer, primary_key=True, index=True)

    meal_id = Column(Integer, ForeignKey("meals.id"), nullable=False)
    name = Column(String, index=True, nullable=False)

    day_type = Column(String, nullable=False, default="training")

    gram_step = Column(Float, nullable=False, default=1.0)

    total_kcal = Column(Float, nullable=False, default=0.0)
    total_protein = Column(Float, nullable=False, default=0.0)
    total_carbs = Column(Float, nullable=False, default=0.0)
    total_fat = Column(Float, nullable=False, default=0.0)

    meal = relationship("Meal", back_populates="optimized")
    items = relationship("OptimizedMealItem", back_populates="optimized_meal", cascade="all, delete-orphan")


class OptimizedMealItem(Base):
    __tablename__ = "optimized_meal_items"
    __table_args__ = (
        UniqueConstraint("optimized_meal_id", "ingredient_id", name="uq_optmeal_ingredient"),
    )

    id = Column(Integer, primary_key=True, index=True)
    optimized_meal_id = Column(Integer, ForeignKey("optimized_meals.id"), nullable=False)
    ingredient_id = Column(Integer, ForeignKey("ingredients.id"), nullable=False)

    min_g = Column(Float, nullable=False, default=0.0)
    max_g = Column(Float, nullable=False, default=10000.0)

    grams = Column(Float, nullable=False, default=0.0)

    optimized_meal = relationship("OptimizedMeal", back_populates="items")
    ingredient = relationship("Ingredient")