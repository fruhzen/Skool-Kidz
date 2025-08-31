from database import Database, StudentDB, DepartmentDB, SubjectDB
from fastapi import Depends

# Initialize database instance
db_instance = Database()
student_db = None
department_db = None
subject_db = None

async def get_db():
    """Dependency to get database instance"""
    # Ensure database is connected - compare with None instead of using boolean check
    if db_instance.db is None:
        await db_instance.startup()
    return db_instance.db

async def get_student_db():
    """Dependency to get StudentDB instance"""
    global student_db
    # Compare with None instead of using boolean check
    if db_instance.db is None:
        await db_instance.startup()
    if student_db is None:
        student_db = StudentDB(db_instance.db)
    return student_db

async def get_department_db():
    """Dependency to get DepartmentDB instance"""
    global department_db
    # Compare with None instead of using boolean check
    if db_instance.db is None:
        await db_instance.startup()
    if department_db is None:
        department_db = DepartmentDB(db_instance.db)
    return department_db

async def get_subject_db():
    """Dependency to get SubjectDB instance"""
    global subject_db
    # Compare with None instead of using boolean check
    if db_instance.db is None:
        await db_instance.startup()
    if subject_db is None:
        subject_db = SubjectDB(db_instance.db)
    return subject_db