from fastapi import FastAPI, Depends, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import OAuth2PasswordBearer

from sqlalchemy.orm import Session

from google.oauth2 import id_token
from google.auth.transport import requests as google_requests

from jose import JWTError, jwt
from datetime import datetime, timedelta

import models, schemas
from models import User
from database import engine, get_db

# ================== APP ==================
app = FastAPI(title="Workout Tracker API")


# ================== CORS ==================
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ================== DATABASE ==================
models.Base.metadata.create_all(bind=engine)


# ================== JWT CONFIG ==================
SECRET_KEY = "CHANGE_THIS_SECRET_LATER"
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="token")


# ================== JWT HELPERS ==================
def create_access_token(data: dict, expires_delta: timedelta | None = None):
    to_encode = data.copy()
    expire = datetime.utcnow() + (expires_delta or timedelta(minutes=15))
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)


def get_current_user(
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db)
):
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid authentication credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )

    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        user_id = payload.get("user_id")
        if user_id is None:
            raise credentials_exception
    except JWTError:
        raise credentials_exception

    user = db.query(User).filter(User.id == user_id).first()
    if user is None:
        raise credentials_exception

    return user


# ================== ROOT ==================
@app.get("/")
def root():
    return {"message": "Workout Tracker API is running"}


# ================== WORKOUT ROUTES (AUTH REQUIRED) ==================
@app.get("/workouts", response_model=list[schemas.WorkoutResponse])
def get_workouts(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    return db.query(models.Workout).filter(
        models.Workout.user_id == current_user.id
    ).all()


@app.post("/workouts")
def create_workout(
    workout: schemas.WorkoutCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    new_workout = models.Workout(
        date=workout.date,
        day=workout.date.strftime("%A"),
        muscle_group=workout.muscle_group,
        notes=workout.notes,
        user_id=current_user.id
    )

    db.add(new_workout)
    db.commit()
    db.refresh(new_workout)

    for ex in workout.exercises:
        db.add(models.Exercise(
            name=ex.name,
            sets=ex.sets,
            reps=ex.reps,
            weight=ex.weight,
            workout_id=new_workout.id
        ))

    db.commit()
    return {"message": "Workout created", "id": new_workout.id}


@app.put("/workouts/{workout_id}")
def update_workout(
    workout_id: int,
    workout: schemas.WorkoutCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    existing_workout = db.query(models.Workout).filter(
        models.Workout.id == workout_id,
        models.Workout.user_id == current_user.id
    ).first()

    if not existing_workout:
        raise HTTPException(status_code=404, detail="Workout not found")

    existing_workout.date = workout.date
    existing_workout.day = workout.date.strftime("%A")
    existing_workout.muscle_group = workout.muscle_group
    existing_workout.notes = workout.notes

    db.query(models.Exercise).filter(
        models.Exercise.workout_id == workout_id
    ).delete()

    for ex in workout.exercises:
        db.add(models.Exercise(
            name=ex.name,
            sets=ex.sets,
            reps=ex.reps,
            weight=ex.weight,
            workout_id=workout_id
        ))

    db.commit()
    return {"message": "Workout updated successfully"}

@app.delete("/workouts/{workout_id}")
def delete_workout(
    workout_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    workout = db.query(models.Workout).filter(
        models.Workout.id == workout_id,
        models.Workout.user_id == current_user.id
    ).first()

    if not workout:
        raise HTTPException(status_code=404, detail="Workout not found")

    db.delete(workout)
    db.commit()

    return {"message": "Workout deleted successfully"}

# ================== GOOGLE LOGIN ==================
@app.post("/auth/google")
def google_login(payload: dict, db: Session = Depends(get_db)):
    try:
        idinfo = id_token.verify_oauth2_token(
            payload["token"],
            google_requests.Request(),
            None
        )
    except Exception:
        raise HTTPException(status_code=401, detail="Invalid Google token")

    email = idinfo.get("email")
    name = idinfo.get("name")
    google_id = idinfo.get("sub")

    if not email:
        raise HTTPException(status_code=400, detail="Email not available")

    user = db.query(User).filter(User.email == email).first()

    if not user:
        user = User(
            email=email,
            name=name,
            google_id=google_id
        )
        db.add(user)
        db.commit()
        db.refresh(user)

    access_token = create_access_token(
        data={"user_id": user.id},
        expires_delta=timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    )

    return {
        "access_token": access_token,
        "token_type": "bearer",
        "user": {
            "id": user.id,
            "email": user.email,
            "name": user.name
        }
    }
