"""Sprint 11b (docs/SPRINT11B_DISENO.md §4.1): estado del evento, cierre (A10), cancelación (P-42), encuesta (P-46) y retención (P-45).

Los eventos que ya existen quedan CONFIRMED. `payment_kind` suma REFUND; esta migración no lo usa (PostgreSQL no deja usar
un valor nuevo del enum en la transacción que lo agrega).
El downgrade pierde datos que el esquema 0026 no puede guardar: los eventos CANCELLED (su fecha volvería a estar ocupada),
los pagos REFUND, las encuestas, los avisos de cancelación y los cierres guardados (asistencia y consumos extra).

Revision ID: 0027
Revises: 0026
Create Date: 2026-12-22 15:00:00
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '0027'
down_revision = '0026'
branch_labels = None
depends_on = None

MONEY = sa.Numeric(12, 2)
TS = sa.DateTime(timezone=True)
EVENT_STATUS = postgresql.ENUM('CONFIRMED', 'CLOSED', 'CANCELLED', name='event_status', create_type=False)
COLUMNS = ['status', 'cancelled_at', 'cancelled_by', 'cancel_reason', 'cancel_days_before', 'refund_percentage', 'paid_total_at_cancel',
           'refund_amount', 'notify_guests', 'closed_at', 'closed_by', 'closure_json', 'survey_due_at', 'guest_data_purged_at']


def upgrade() -> None:
    op.execute("ALTER TYPE payment_kind ADD VALUE IF NOT EXISTS 'REFUND'")
    op.execute("CREATE TYPE event_status AS ENUM ('CONFIRMED', 'CLOSED', 'CANCELLED')")
    op.add_column('events', sa.Column('status', EVENT_STATUS, server_default='CONFIRMED', nullable=False))
    op.add_column('events', sa.Column('cancelled_at', TS))
    op.add_column('events', sa.Column('cancelled_by', sa.UUID(), sa.ForeignKey('users.id', name='events_cancelled_by_fkey', ondelete='SET NULL')))
    op.add_column('events', sa.Column('cancel_reason', sa.Text()))
    op.add_column('events', sa.Column('cancel_days_before', sa.Integer()))
    op.add_column('events', sa.Column('refund_percentage', sa.Numeric(5, 2)))
    op.add_column('events', sa.Column('paid_total_at_cancel', MONEY))
    op.add_column('events', sa.Column('refund_amount', MONEY))
    op.add_column('events', sa.Column('notify_guests', sa.Boolean()))
    op.add_column('events', sa.Column('closed_at', TS))
    op.add_column('events', sa.Column('closed_by', sa.UUID(), sa.ForeignKey('users.id', name='events_closed_by_fkey', ondelete='SET NULL')))
    op.add_column('events', sa.Column('closure_json', postgresql.JSONB()))
    op.add_column('events', sa.Column('survey_due_at', TS))
    op.add_column('events', sa.Column('guest_data_purged_at', TS))
    op.create_check_constraint('ck_events_cancelled', 'events', "(status = 'CANCELLED') = (cancelled_at IS NOT NULL)")
    op.create_check_constraint('ck_events_closed', 'events',
                               "(status = 'CLOSED') = (closed_at IS NOT NULL AND closure_json IS NOT NULL AND survey_due_at IS NOT NULL)")
    op.create_check_constraint('ck_events_purged', 'events', "guest_data_purged_at IS NULL OR status <> 'CONFIRMED'")
    op.drop_constraint('uq_events_location_date', 'events', type_='unique')
    op.create_index('uq_events_location_date_active', 'events', ['location_id', 'event_date'], unique=True,
                    postgresql_where=sa.text("status <> 'CANCELLED'"))
    op.create_index('ix_events_retention', 'events', ['status', 'event_date'], postgresql_where=sa.text("guest_data_purged_at IS NULL"))
    op.create_index('ix_events_survey_due', 'events', ['survey_due_at'], postgresql_where=sa.text("status = 'CLOSED'"))

    op.create_table(
        'survey_responses',
        sa.Column('id', sa.UUID(), primary_key=True),
        sa.Column('tenant_id', sa.UUID(), sa.ForeignKey('tenants.id', ondelete='CASCADE'), nullable=False),
        sa.Column('event_id', sa.UUID(), sa.ForeignKey('events.id', ondelete='CASCADE'), nullable=False),
        sa.Column('guest_id', sa.UUID(), sa.ForeignKey('guests.id', ondelete='CASCADE')),
        sa.Column('salon', sa.SmallInteger()),
        sa.Column('banquet', sa.SmallInteger()),
        sa.Column('service', sa.SmallInteger()),
        sa.Column('comment', sa.Text()),
        sa.Column('sent_at', TS),
        sa.Column('skipped_at', TS),
        sa.Column('attempts', sa.SmallInteger(), server_default='0', nullable=False),
        sa.Column('retry_at', TS),
        sa.Column('rated_at', TS),
        sa.Column('comment_at', TS),
        sa.Column('created_at', TS, server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint('salon BETWEEN 1 AND 5', name='ck_survey_salon'),
        sa.CheckConstraint('banquet BETWEEN 1 AND 5', name='ck_survey_banquet'),
        sa.CheckConstraint('service BETWEEN 1 AND 5', name='ck_survey_service'),
        sa.CheckConstraint('length(comment) <= 1000', name='ck_survey_comment'),
    )
    for col in ('tenant_id', 'event_id', 'guest_id'):
        op.create_index(f'ix_survey_responses_{col}', 'survey_responses', [col])
    op.create_index('uq_survey_event_guest', 'survey_responses', ['event_id', 'guest_id'], unique=True,
                    postgresql_where=sa.text('guest_id IS NOT NULL'))
    op.create_index('uq_survey_event_host', 'survey_responses', ['event_id'], unique=True, postgresql_where=sa.text('guest_id IS NULL'))

    op.create_table(
        'cancel_notices',
        sa.Column('id', sa.UUID(), primary_key=True),
        sa.Column('tenant_id', sa.UUID(), sa.ForeignKey('tenants.id', ondelete='CASCADE'), nullable=False),
        sa.Column('event_id', sa.UUID(), sa.ForeignKey('events.id', ondelete='CASCADE'), nullable=False),
        sa.Column('guest_id', sa.UUID(), sa.ForeignKey('guests.id', ondelete='CASCADE'), nullable=False, unique=True),
        sa.Column('sent_at', TS),
        sa.Column('skipped_at', TS),
        sa.Column('attempts', sa.SmallInteger(), server_default='0', nullable=False),
        sa.Column('retry_at', TS),
        sa.Column('created_at', TS, server_default=sa.func.now(), nullable=False),
    )
    op.create_index('ix_cancel_notices_event_id', 'cancel_notices', ['event_id'])
    op.create_index('ix_cancel_notices_pending', 'cancel_notices', ['tenant_id'],
                    postgresql_where=sa.text('sent_at IS NULL AND skipped_at IS NULL'))


def downgrade() -> None:
    op.drop_table('cancel_notices')
    op.drop_table('survey_responses')
    op.execute("DELETE FROM payments WHERE kind = 'REFUND'")
    op.execute("DELETE FROM events WHERE status = 'CANCELLED'")
    op.execute("ALTER TYPE payment_kind RENAME TO payment_kind_0027")
    op.execute("CREATE TYPE payment_kind AS ENUM ('DEPOSIT', 'SECOND', 'FINAL')")
    op.execute("ALTER TABLE payments ALTER COLUMN kind TYPE payment_kind USING kind::text::payment_kind")
    op.execute("DROP TYPE payment_kind_0027")
    for index in ('uq_events_location_date_active', 'ix_events_retention', 'ix_events_survey_due'):
        op.drop_index(index, table_name='events')
    for check in ('ck_events_cancelled', 'ck_events_closed', 'ck_events_purged'):
        op.drop_constraint(check, 'events', type_='check')
    for column in COLUMNS:
        op.drop_column('events', column)
    op.execute("DROP TYPE event_status")
    op.create_unique_constraint('uq_events_location_date', 'events', ['location_id', 'event_date'])
