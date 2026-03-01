import numpy as np
import cvxpy as cp


def _solve_problem(prob: cp.Problem, preferred_solvers: list[str], verbose: bool = False):
    last_err = None
    for s in preferred_solvers:
        try:
            prob.solve(solver=getattr(cp, s), verbose=verbose)
            if prob.status in (cp.OPTIMAL, cp.OPTIMAL_INACCURATE) and prob.value is not None:
                return
        except Exception as e:
            last_err = e
            continue
    if last_err:
        raise RuntimeError(f"Optimization failed. Last solver error: {last_err}")
    raise RuntimeError("Optimization failed. No solver succeeded.")


def optimize_shake(ingredient_rows, target, weights):
    """
    Single-stage optimization (no base_g):
      Minimize weighted normalized macro deviation (L1)
      + optional: mild L2 on residual, total-grams penalty, sparsity.

    ingredient_rows: list[dict] each with:
      kcal_per_g, protein_per_g, carbs_per_g, fat_per_g
      min_g (default 0)
      max_g (default practical infinity)

    target: dict with keys: kcal, protein, carbs, fat

    weights: dict with optional keys:
      w_kcal, w_protein, w_carbs, w_fat (default 1)
      gram_step (default 1.0)
      max_default (default 10000.0)
      scale_floor (default 1.0)
      w_l2_macro (default 0.0)
      w_total_grams (default 0.0)
      w_sparsity (default 0.0)
      verbose (default False)
      return_debug (default False)

    Returns:
      grams (np.array)
      totals dict
      (optional) debug dict if return_debug True
    """
    if not ingredient_rows:
        raise RuntimeError("No ingredients to optimize.")

    b = np.array(
        [
            float(target.get("kcal", 0.0)),
            float(target.get("protein", 0.0)),
            float(target.get("carbs", 0.0)),
            float(target.get("fat", 0.0)),
        ],
        dtype=float,
    )

    w = np.array(
        [
            float(weights.get("w_kcal", 1.0)),
            float(weights.get("w_protein", 1.0)),
            float(weights.get("w_carbs", 1.0)),
            float(weights.get("w_fat", 1.0)),
        ],
        dtype=float,
    )
    w = np.maximum(w, 0.0)

    gram_step = float(weights.get("gram_step", 1.0))
    max_default = float(weights.get("max_default", 10000.0))
    scale_floor = float(weights.get("scale_floor", 1.0))

    w_l2_macro = float(weights.get("w_l2_macro", 0.0))
    w_total_grams = float(weights.get("w_total_grams", 0.0))
    w_sparsity = float(weights.get("w_sparsity", 0.0))

    verbose = bool(weights.get("verbose", False))
    return_debug = bool(weights.get("return_debug", False))

    n = len(ingredient_rows)
    A = np.zeros((4, n), dtype=float)
    mins = np.zeros(n, dtype=float)
    maxs = np.zeros(n, dtype=float)

    for i, r in enumerate(ingredient_rows):
        A[0, i] = float(r["kcal_per_g"])
        A[1, i] = float(r["protein_per_g"])
        A[2, i] = float(r["carbs_per_g"])
        A[3, i] = float(r["fat_per_g"])

        mn = float(r.get("min_g", 0.0))
        mx_raw = r.get("max_g", None)

        if mx_raw is None:
            mx = max_default
        else:
            mx = float(mx_raw)
            if mx <= 0.0:
                mx = max_default

        if mx < mn:
            mn, mx = mx, mn

        mins[i] = max(0.0, mn)
        maxs[i] = max(0.0, mx)

    x = cp.Variable(n)
    totals = A @ x
    residual = totals - b

    scale = np.maximum(np.abs(b), scale_floor)
    res_norm_l1 = cp.multiply(1.0 / scale, cp.abs(residual))
    macro_l1 = cp.sum(cp.multiply(w, res_norm_l1))

    obj_terms = [macro_l1]

    if w_l2_macro > 0.0:
        res2 = cp.sum_squares(cp.multiply(1.0 / scale, residual))
        obj_terms.append(w_l2_macro * res2)

    if w_total_grams > 0.0:
        obj_terms.append(w_total_grams * cp.sum(x))

    if w_sparsity > 0.0:
        obj_terms.append(w_sparsity * cp.norm1(x))

    constraints = [x >= mins, x <= maxs, x >= 0]

    prob = cp.Problem(cp.Minimize(cp.sum(obj_terms)), constraints)
    _solve_problem(prob, preferred_solvers=["ECOS", "SCS", "OSQP"], verbose=verbose)

    if x.value is None:
        raise RuntimeError("Optimization failed (no solution). Check bounds/targets/weights.")

    grams = np.maximum(np.array(x.value, dtype=float), 0.0)

    if gram_step and gram_step > 0:
        grams = np.round(grams / gram_step) * gram_step
        grams = np.clip(grams, mins, maxs)

    tot = A @ grams
    totals_dict = {
        "kcal": float(tot[0]),
        "protein": float(tot[1]),
        "carbs": float(tot[2]),
        "fat": float(tot[3]),
    }

    if not return_debug:
        return grams, totals_dict

    debug = {
        "value": float(prob.value) if prob.value is not None else None,
        "status": prob.status,
        "target": {"kcal": float(b[0]), "protein": float(b[1]), "carbs": float(b[2]), "fat": float(b[3])},
        "totals": totals_dict,
        "mins": mins.tolist(),
        "maxs": maxs.tolist(),
        "grams": grams.tolist(),
    }
    return grams, totals_dict, debug