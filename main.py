from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from typing import List
import random
from collections import deque

# --- 1. EXERCISE DATABASE ---
EXERCISE_DB = [
    {"name": "Push-ups", "category": "Push", "type": "Strength", "base_reps": 10, "max_reps": 40, "difficulty": 1.2, "min_level": 1},
    {"name": "Diamond Push-ups", "category": "Push", "type": "Strength", "base_reps": 8, "max_reps": 30, "difficulty": 1.5, "min_level": 2},
    {"name": "Dumbbell Rows", "category": "Pull", "type": "Strength", "base_reps": 10, "max_reps": 20, "difficulty": 1.3, "min_level": 1},
    {"name": "Pull-ups", "category": "Pull", "type": "Strength", "base_reps": 5, "max_reps": 20, "difficulty": 2.0, "min_level": 2},
    {"name": "Squats", "category": "Legs", "type": "Strength", "base_reps": 15, "max_reps": 50, "difficulty": 1.1, "min_level": 1},
    {"name": "Plank", "category": "Core", "type": "Mobility", "base_duration": 60, "max_duration": 180, "difficulty": 1.0, "min_level": 1},
    {"name": "Burpees", "category": "Cardio", "type": "Cardio", "base_duration": 45, "max_duration": 120, "difficulty": 1.8, "min_level": 1},
    {"name": "Active Stretching", "category": "Mobility", "type": "Recovery", "base_duration": 180, "max_duration": 600, "difficulty": 0.5, "min_level": 1}
]

# --- 2. ENGINE CLASSES ---
class Player:
    def __init__(self, goal="Muscle Gain"):
        self.goal = goal
        self.level = 1
        self.xp = 0
        self.fatigue = 0 
        self.total_days_active = 0
        self.recent_history = deque(maxlen=4)
        self.performance_data = {}
        self.strength_scores = {"Push": 10, "Pull": 10, "Legs": 10, "Core": 10}
        self.weekly_start_scores = self.strength_scores.copy()
        
        for ex in EXERCISE_DB:
            self.performance_data[ex["name"]] = {
                "target_reps": ex.get("base_reps", 0),
                "target_duration": ex.get("base_duration", 0),
                "baseline": ex.get("base_reps", ex.get("base_duration", 0))
            }

    def get_xp_requirement(self):
        return self.level * 150

class GamifiedCoachingEngine:
    def __init__(self, player):
        self.player = player
        self.fatigue_threshold = 80

    def generate_day(self):
        self.player.total_days_active += 1
        day = self.player.total_days_active
        is_deload = (day % 10 == 0)
        
        if self.player.fatigue >= self.fatigue_threshold and not is_deload:
            focus, intensity, fatigue_cost = "Active Recovery", "Light", -40
        elif is_deload:
            focus, intensity, fatigue_cost = "Deload", "Very Light", -50
        else:
            schedule = [
                {"focus": "Upper Body", "intensity": "Moderate", "cost": 15},
                {"focus": "Lower Body", "intensity": "Hard", "cost": 25},
                {"focus": "Full Body", "intensity": "Moderate", "cost": 15},
                {"focus": "Active Recovery", "intensity": "Light", "cost": -30}
            ]
            config = schedule[(day - 1) % 4]
            focus, intensity, fatigue_cost = config["focus"], config["intensity"], config["cost"]

        available = [ex for ex in EXERCISE_DB if ex["name"] not in self.player.recent_history and ex["min_level"] <= self.player.level]
        
        selection = []
        if focus in ["Active Recovery", "Deload"]:
            pool = [ex for ex in available if ex["type"] == "Recovery"]
            selection = random.sample(pool, min(2, len(pool)))
        elif focus == "Full Body":
            for c in ["Push", "Pull", "Legs"]:
                pool = [ex for ex in available if ex["category"] == c]
                if pool: selection.append(random.choice(pool))
        else:
            target_cats = ["Push", "Pull"] if focus == "Upper Body" else ["Legs"]
            strength = [ex for ex in available if ex["category"] in target_cats]
            selection = random.sample(strength, min(2, len(strength)))

        daily_tasks = []
        for ex in selection:
            name = ex["name"]
            targets = self.player.performance_data[name]
            sets = 4 if self.player.goal == "Muscle Gain" else 3
            if focus in ["Active Recovery", "Deload"]: sets = 1
            
            task = {"exercise": name, "category": ex["category"], "sets": sets}
            modifier = 0.5 if is_deload else 1.0
            
            if targets["target_reps"] > 0:
                task["reps"] = max(1, int(targets["target_reps"] * modifier))
            else:
                task["duration_sec"] = max(10, int(targets["target_duration"] * modifier))
            
            daily_tasks.append(task)
            self.player.recent_history.append(name)

        return {
            "day": day,
            "level": self.player.level,
            "focus": focus,
            "tasks": daily_tasks
        }, fatigue_cost

    def process_feedback(self, generated_tasks, ratings, fatigue_cost):
        self.player.fatigue = max(0, min(100, self.player.fatigue + fatigue_cost))
        day_xp = 0
        level_up = False

        for task, rating in zip(generated_tasks, ratings):
            name = task["exercise"]
            ex_data = next(ex for ex in EXERCISE_DB if ex["name"] == name)
            data = self.player.performance_data[name]
            
            volume = (task.get("reps", 0) * task["sets"]) if "reps" in task else (task.get("duration_sec", 0) / 2)
            base_xp = volume * ex_data["difficulty"]
            
            fatigue_mult = 1.0 + (self.player.fatigue / 100)
            rating_mult = {"easy": 1.2, "medium": 1.0, "hard": 0.8, "failed": 0.2}.get(rating, 1.0)
            day_xp += int(base_xp * fatigue_mult * rating_mult)

            if rating == "easy" and ex_data["type"] == "Strength":
                if data["target_reps"] > 0:
                    data["target_reps"] = min(ex_data["max_reps"], data["target_reps"] + 1)
                self.player.strength_scores[ex_data["category"]] += 2

        self.player.xp += day_xp
        while self.player.xp >= self.player.get_xp_requirement():
            self.player.xp -= self.player.get_xp_requirement()
            self.player.level += 1
            level_up = True

        return day_xp, level_up

# --- 3. FASTAPI SETUP & IN-MEMORY DB ---
app = FastAPI(title="Solo Leveling API")

# Simulated Database: { user_id: { "player": Player_Object, "pending_tasks": [], "pending_fatigue_cost": 0 } }
db = {}

# --- 4. PYDANTIC MODELS ---
class TaskFeedback(BaseModel):
    exercise: str
    rating: str

class CompleteRequest(BaseModel):
    user_id: str
    feedback: List[TaskFeedback]

# --- 5. ENDPOINTS ---
@app.get("/daily/{user_id}")
def get_daily_workout(user_id: str):
    # Initialize user if they don't exist
    if user_id not in db:
        db[user_id] = {
            "player": Player(goal="Muscle Gain"),
            "pending_tasks": [],
            "pending_fatigue_cost": 0
        }
    
    user_data = db[user_id]
    engine = GamifiedCoachingEngine(user_data["player"])
    
    # Generate and store state (Solves State Sync issue)
    workout_data, fatigue_cost = engine.generate_day()
    user_data["pending_tasks"] = workout_data["tasks"]
    user_data["pending_fatigue_cost"] = fatigue_cost
    
    return {"status": "success", "data": workout_data}

@app.post("/complete")
def complete_workout(request: CompleteRequest):
    user_id = request.user_id
    if user_id not in db:
        raise HTTPException(status_code=404, detail="User not found. Call /daily first.")
    
    user_data = db[user_id]
    pending_tasks = user_data["pending_tasks"]
    
    if not pending_tasks:
        raise HTTPException(status_code=400, detail="No active workout found for today.")
    
    # Map feedback safely to generated tasks
    ratings = [next((f.rating for f in request.feedback if f.exercise == t["exercise"]), "medium") for t in pending_tasks]
    
    engine = GamifiedCoachingEngine(user_data["player"])
    xp_earned, leveled_up = engine.process_feedback(
        generated_tasks=pending_tasks,
        ratings=ratings,
        fatigue_cost=user_data["pending_fatigue_cost"]
    )
    
    # Clear active state after processing
    user_data["pending_tasks"] = []
    user_data["pending_fatigue_cost"] = 0
    
    return {
        "status": "success",
        "xp_earned": xp_earned,
        "leveled_up": leveled_up,
        "new_level": user_data["player"].level,
        "current_fatigue": user_data["player"].fatigue,
        "total_xp": user_data["player"].xp
    }