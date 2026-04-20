import os

from sqlalchemy import (
    Boolean,
    Column,
    Integer,
    MetaData,
    String,
    Table,
    Text,
    and_,
    create_engine,
    select,
)
from sqlalchemy.exc import SQLAlchemyError

from HTEChem.config import get_database_url


metadata = MetaData()
sample_measurement = Table(
    "sample_measurement",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("x_index", Integer),
    Column("y_index", Integer),
    Column("sample_id", String(100)),
    Column("cv_file_path", Text),
    Column("has_peak", Boolean),
)


def get_engine():
    return create_engine(get_database_url())


def save_cv_record_to_db(sample_id, x_index, y_index, cv_file_path, has_peak):
    if not cv_file_path:
        print(
            "Skipping database insert because no CV file path was provided "
            f"for sample {sample_id}."
        )
        return False

    try:
        engine = get_engine()
        with engine.connect() as conn:
            stmt = select(sample_measurement.c.id).where(
                and_(
                    sample_measurement.c.sample_id == sample_id,
                    sample_measurement.c.x_index == x_index,
                    sample_measurement.c.y_index == y_index,
                    sample_measurement.c.cv_file_path == cv_file_path,
                )
            )
            result = conn.execute(stmt).fetchone()
            if result:
                print(
                    "Record already exists and will not be inserted again: "
                    f"{sample_id} ({x_index}, {y_index}) "
                    f"{os.path.basename(cv_file_path)}"
                )
                return True

            conn.execute(
                sample_measurement.insert().values(
                    sample_id=sample_id,
                    x_index=x_index,
                    y_index=y_index,
                    cv_file_path=cv_file_path,
                    has_peak=has_peak,
                )
            )
            conn.commit()
            return True
    except SQLAlchemyError as exc:
        print(f"Database write failed: {exc}")
        return False
