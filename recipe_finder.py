# recipe_finder.py
import requests
import json
import os

# Files
FAV_FILE = "favourites.json"
SEARCH_LOG = "search_count.json"

# ----------------------------------------
# CLASS: Recipe
# ----------------------------------------
class Recipe:
    def __init__(self, id, name, category, area, instructions, ingredients, thumbnail_url):
        self.id = id
        self.name = name
        self.category = category
        self.area = area
        self.instructions = instructions or ""
        self.ingredients = ingredients or []
        self.thumbnail_url = thumbnail_url

    @classmethod
    def from_api_json(cls, meal):
        ingredients = []
        if not meal:
            return None
        for i in range(1, 21):
            ing = meal.get(f"strIngredient{i}")
            meas = meal.get(f"strMeasure{i}")
            if ing and ing.strip():
                ingredients.append((ing.strip(), (meas or "").strip()))
        return cls(
            id=meal.get("idMeal"),
            name=meal.get("strMeal"),
            category=meal.get("strCategory"),
            area=meal.get("strArea"),
            instructions=meal.get("strInstructions"),
            ingredients=ingredients,
            thumbnail_url=meal.get("strMealThumb")
        )

    def display_full(self):
        print("\n===== RECIPE DETAILS =====")
        print(f"Name: {self.name}")
        print(f"Category: {self.category}")
        print(f"Region: {self.area}")
        print(f"Image URL: {self.thumbnail_url}\n")

        print("Ingredients:")
        # show up to first 8 ingredients then ...
        show_count = min(8, len(self.ingredients))
        for i in range(show_count):
            ing, meas = self.ingredients[i]
            print(f" - {ing}: {meas}")
        if len(self.ingredients) > show_count:
            print(" ...")

        print("\nInstructions:")
        # Hide full instructions until user presses ENTER
        print("(Full instructions hidden – press ENTER to view)")
        input("")  # wait for keypress
        print("\n----- FULL INSTRUCTIONS -----\n")
        print(self.instructions.strip() if self.instructions else "No instructions available.")
        print("\n==========================\n")

    def to_dict(self):
        return {
            "id": self.id,
            "name": self.name,
            "category": self.category,
            "area": self.area
        }


# ----------------------------------------
# CLASS: RecipeAPI
# ----------------------------------------
class RecipeAPI:
    BASE = "https://www.themealdb.com/api/json/v1/1/"

    def _get_json(self, endpoint):
        try:
            r = requests.get(self.BASE + endpoint, timeout=7)
            r.raise_for_status()
            return r.json()
        except requests.exceptions.RequestException:
            return None

    def ingredient_search(self, ingredient):
        """Worldwide ingredient list: returns list, [] if no results, None on error"""
        data = self._get_json(f"filter.php?i={ingredient}")
        if data is None:
            return None
        return data.get("meals") or []

    def indian_recipes(self):
        data = self._get_json("filter.php?a=Indian")
        if data is None:
            return None
        return data.get("meals") or []

    def get_details(self, meal_id):
        data = self._get_json(f"lookup.php?i={meal_id}")
        if data is None:
            return None
        meals = data.get("meals")
        return meals[0] if meals else None


# ----------------------------------------
# CLASS: RecipeManager
# ----------------------------------------
class RecipeManager:
    def __init__(self, api: RecipeAPI):
        self.api = api
        # category mapping for simple Veg/Non-Veg/Dessert classification
        self.nonveg_keywords = {"chicken", "lamb", "pork", "beef", "goat", "seafood", "fish", "meat"}
        self.veg_keywords = {"vegetarian", "vegan", "side", "starter", "misc", "breakfast", "vegetable"}
        # Dessert is treated specially when strCategory == "Dessert"

    # Indian-only ingredient search (intersection)
    def search_indian_by_ingredient(self, ingredient):
        world = self.api.ingredient_search(ingredient)
        indian = self.api.indian_recipes()
        if world is None or indian is None:
            return None
        indian_ids = {m["idMeal"] for m in indian}
        matched = [m for m in world if m["idMeal"] in indian_ids]
        # update search count
        self._update_search_count(ingredient)
        return matched

    def show_all_indian(self):
        return self.api.indian_recipes()

    def get_recipe(self, meal_id):
        data = self.api.get_details(meal_id)
        return Recipe.from_api_json(data) if data else None

    # Save favourites (avoid duplicates)
    def save_favourite(self, recipe: Recipe):
        try:
            with open(FAV_FILE, "r", encoding="utf-8") as f:
                favs = json.load(f)
        except (FileNotFoundError, json.JSONDecodeError):
            favs = []

        if any(f.get("id") == recipe.id for f in favs):
            print("✔ Recipe already in favourites.\n")
            return

        favs.append(recipe.to_dict())
        with open(FAV_FILE, "w", encoding="utf-8") as f:
            json.dump(favs, f, indent=4, ensure_ascii=False)
        print("✔ Saved to favourites!\n")

    def show_favourites(self):
        try:
            with open(FAV_FILE, "r", encoding="utf-8") as f:
                favs = json.load(f)
        except (FileNotFoundError, json.JSONDecodeError):
            print("\n❌ No favourites found!\n")
            return
        if not favs:
            print("\n❌ No favourites saved yet!\n")
            return
        print("\n===== FAVOURITE RECIPES =====")
        for f in favs:
            print(f"ID: {f['id']} | {f['name']} | {f.get('category', '')} | {f.get('area','')}")
        print("===================================\n")

    # Category filter (Vegetarian / Non-Vegetarian / Dessert)
    def filter_by_category(self, category_label):
        """
        category_label: one of 'vegetarian', 'non-vegetarian', 'dessert'
        We'll fetch Indian recipes and check full details' strCategory field.
        """
        indian = self.api.indian_recipes()
        if indian is None:
            return None
        out = []
        for m in indian:
            details = self.api.get_details(m["idMeal"])
            if not details:
                continue
            cat = (details.get("strCategory") or "").strip().lower()
            # Dessert exact match
            if category_label == "dessert":
                if cat == "dessert":
                    out.append(m)
                continue
            # veg vs nonveg heuristics
            if category_label == "vegetarian":
                # if category explicitly says vegetarian or vegan or matches veg keywords
                if cat in self.veg_keywords or "vegetarian" in cat or "vegan" in cat:
                    out.append(m)
                # also try to filter out obvious non-veg categories
                else:
                    # skip if non-veg keyword present
                    if not any(k in cat for k in self.nonveg_keywords):
                        out.append(m)
            elif category_label == "non-vegetarian":
                if cat in self.nonveg_keywords or any(k in cat for k in self.nonveg_keywords):
                    out.append(m)
        return out

    # Search count tracking
    def _update_search_count(self, ingredient):
        try:
            if not os.path.exists(SEARCH_LOG):
                with open(SEARCH_LOG, "w", encoding="utf-8") as f:
                    json.dump({}, f)
            with open(SEARCH_LOG, "r", encoding="utf-8") as f:
                data = json.load(f)
        except (FileNotFoundError, json.JSONDecodeError):
            data = {}
        data[ingredient] = data.get(ingredient, 0) + 1
        with open(SEARCH_LOG, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=4, ensure_ascii=False)

    def show_top_searched(self, top_n=10):
        if not os.path.exists(SEARCH_LOG):
            print("\nNo searches yet!\n")
            return
        try:
            with open(SEARCH_LOG, "r", encoding="utf-8") as f:
                data = json.load(f)
        except (FileNotFoundError, json.JSONDecodeError):
            print("\nNo searches yet!\n")
            return
        sorted_items = sorted(data.items(), key=lambda x: x[1], reverse=True)[:top_n]
        print("\n🔥 TOP SEARCHED INGREDIENTS (Indian Recipes)")
        for ing, cnt in sorted_items:
            print(f"{ing} → {cnt} searches")
        print("===========================================\n")


# ----------------------------------------
# MAIN Program
# ----------------------------------------
def main():
    api = RecipeAPI()
    manager = RecipeManager(api)

    while True:
        print("\n============= INDIAN RECIPE FINDER =============")
        print("1. Search Indian Recipe by Ingredient")
        print("2. Show All Indian Recipes")
        print("3. View Favourites")
        print("4. Filter Indian Recipes by Category")
        print("5. Top 10 Most Searched Ingredients")
        print("6. Exit")
        print("================================================")

        ch = input("Enter choice: ").strip()

        # 1. Search Indian by ingredient
        if ch == "1":
            ing = input("Enter ingredient: ").strip()
            if not ing:
                print("❌ Ingredient cannot be empty!")
                continue
            results = manager.search_indian_by_ingredient(ing)
            if results is None:
                print("❌ Internet/API error! Check connection and try again.")
                continue
            if not results:
                print("❌ No Indian recipes found for this ingredient!")
                continue
            print("\n🇮🇳 MATCHED INDIAN RECIPES:\n")
            for m in results:
                print(f"ID: {m['idMeal']} | {m['strMeal']}")
            rid = input("\nEnter Recipe ID: ").strip()
            recipe = manager.get_recipe(rid)
            if recipe:
                recipe.display_full()
                if input("Save to favourites? (y/n): ").strip().lower() == "y":
                    manager.save_favourite(recipe)
            else:
                print("❌ Invalid Recipe ID or unable to fetch details.")

        # 2. Show all Indian recipes
        elif ch == "2":
            ind = manager.show_all_indian()
            if ind is None:
                print("❌ Could not load Indian recipes! Check internet.")
                continue
            print("\n🇮🇳 FULL INDIAN MENU:\n")
            for m in ind:
                print(f"ID: {m['idMeal']} | {m['strMeal']}")
            print("")  # newline

        # 3. View favourites
        elif ch == "3":
            manager.show_favourites()

        # 4. Category filter
        elif ch == "4":
            print("\nSelect Category:")
            print("1. Vegetarian")
            print("2. Non-Vegetarian")
            print("3. Dessert")
            opt = input("Choose (1/2/3): ").strip()
            cat_map = {"1": "vegetarian", "2": "non-vegetarian", "3": "dessert"}
            cat = cat_map.get(opt)
            if not cat:
                print("❌ Invalid category choice!")
                continue
            results = manager.filter_by_category(cat)
            if results is None:
                print("❌ Could not fetch category results (API Error).")
                continue
            if not results:
                print("❌ No recipes found for this category.")
                continue
            label = "VEGETARIAN" if cat == "vegetarian" else ("NON-VEGETARIAN" if cat == "non-vegetarian" else "DESSERT")
            print(f"\n🇮🇳 {label} INDIAN RECIPES:\n")
            for m in results:
                print(f"ID: {m['idMeal']} | {m['strMeal']}")
            print("")

        # 5. Top searched
        elif ch == "5":
            manager.show_top_searched()

        # 6. Exit
        elif ch == "6":
            print("Thanks for using Indian Recipe Finder! ❤️")
            break

        else:
            print("❌ Invalid choice! Please enter 1..6")


if __name__ == "__main__":
    main()
