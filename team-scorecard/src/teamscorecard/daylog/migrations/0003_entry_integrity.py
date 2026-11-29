from django.db import migrations

SQL = """
CREATE SEQUENCE daylog_entry_number;
CREATE FUNCTION daylog_entry_integrity() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE parent_engineer uuid; parent_date date;
BEGIN
    SELECT engineer_id, log_date INTO parent_engineer, parent_date
    FROM daylog_dailylog WHERE id = NEW.daily_log_id;
    IF parent_engineer IS DISTINCT FROM NEW.engineer_id OR parent_date IS DISTINCT FROM NEW.entry_date THEN
        RAISE EXCEPTION 'Time entry must match its parent engineer and date' USING ERRCODE = '23514';
    END IF;
    IF mod(NEW.hours, 0.25) <> 0 THEN
        RAISE EXCEPTION 'Time entry requires quarter-hour steps' USING ERRCODE = '23514';
    END IF;
    IF NEW.entry_no = '' OR NEW.entry_no IS NULL THEN
        NEW.entry_no := 'TE-' || lpad(nextval('daylog_entry_number')::text, 6, '0');
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER entry_integrity BEFORE INSERT OR UPDATE ON daylog_timeentry
FOR EACH ROW EXECUTE FUNCTION daylog_entry_integrity();
"""


class Migration(migrations.Migration):
    dependencies = [("daylog", "0002_initial")]
    operations = [
        migrations.RunSQL(
            SQL,
            """
        DROP TRIGGER entry_integrity ON daylog_timeentry;
        DROP FUNCTION daylog_entry_integrity();
        DROP SEQUENCE daylog_entry_number;
    """,
        )
    ]
