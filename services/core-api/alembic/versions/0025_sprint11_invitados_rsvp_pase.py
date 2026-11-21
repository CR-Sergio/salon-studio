"""Sprint 11 (docs/SPRINT11_DISENO.md §5.1): estados del invitado (P-47), varios pases por fila (Q5), intentos tardíos (Q3),
mesas mínimas y datos del evento (P-44), invitación sin hash hasta el pase (P-41, R2) y llaves Ed25519 del pase por tenant.

Revision ID: 0025
Revises: 0024
Create Date: 2026-11-21 12:00:00
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '0025'
down_revision = '0024'
branch_labels = None
depends_on = None

U = postgresql.UUID(as_uuid=True)


def upgrade() -> None:
    # P-47 · SRS §4 GUESTS.rsvp_status
    rsvp = postgresql.ENUM('PENDING', 'CONFIRMED', 'DECLINED', name='rsvp_status')
    rsvp.create(op.get_bind())
    op.execute("UPDATE guests SET rsvp_status = 'PENDING' WHERE rsvp_status IS NULL OR rsvp_status NOT IN ('PENDING', 'CONFIRMED', 'DECLINED')")
    op.execute("ALTER TABLE guests ALTER COLUMN rsvp_status TYPE rsvp_status USING rsvp_status::rsvp_status")
    op.execute("ALTER TABLE guests ALTER COLUMN rsvp_status SET DEFAULT 'PENDING', ALTER COLUMN rsvp_status SET NOT NULL")
    # P-44 · Op §2.4
    op.add_column('guests', sa.Column('allergies', sa.Text(), nullable=True))
    op.add_column('guests', sa.Column('needs_high_chair', sa.Boolean(), nullable=False, server_default='false'))
    op.add_column('guests', sa.Column('group_name', sa.String(120), nullable=True))
    # Q5: una fila cubre N personas, un platillo por persona
    op.add_column('guests', sa.Column('party_size', sa.Integer(), nullable=False, server_default='1'))
    op.create_check_constraint('ck_guests_party_size', 'guests', 'party_size BETWEEN 1 AND 20')
    op.add_column('guests', sa.Column('menu_counts', postgresql.JSONB(), nullable=False, server_default='{}'))
    op.create_check_constraint('ck_guests_menu_counts_object', 'guests', "jsonb_typeof(menu_counts) = 'object'")
    # Q3: el último toque después de la fecha límite
    late = postgresql.ENUM('CONFIRM', 'DECLINE', 'DISH', 'MOVE', name='late_tap')
    late.create(op.get_bind())
    op.add_column('guests', sa.Column('late_rsvp_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('guests', sa.Column('late_rsvp_tap', postgresql.ENUM(name='late_tap', create_type=False), nullable=True))
    op.create_index('uq_guests_event_phone', 'guests', ['event_id', 'phone'], unique=True, postgresql_where=sa.text('phone IS NOT NULL'))

    # P-44: mesas mínimas (la Fase 4 les agrega la geometría)
    op.create_table(
        'event_tables',
        sa.Column('id', U, primary_key=True),
        sa.Column('event_id', U, sa.ForeignKey('events.id', ondelete='CASCADE'), nullable=False, index=True),
        sa.Column('number', sa.Integer(), nullable=False),
        sa.Column('name', sa.String(60), nullable=True),
        sa.UniqueConstraint('event_id', 'number', name='uq_event_tables_event_number'),
        sa.UniqueConstraint('event_id', 'id', name='uq_event_tables_event_id'),
    )
    op.execute("UPDATE guests SET table_id = NULL")  # antes no había mesas: ningún table_id apuntaba a algo
    # La base no deja poner a un invitado en una mesa de otro evento; borrar la mesa solo suelta table_id
    op.execute("ALTER TABLE guests ADD CONSTRAINT fk_guests_event_table FOREIGN KEY (event_id, table_id) "
               "REFERENCES event_tables (event_id, id) ON DELETE SET NULL (table_id)")

    # P-44: datos del evento (dirección y mapa salen de locations)
    op.create_table(
        'event_details',
        sa.Column('event_id', U, sa.ForeignKey('events.id', ondelete='CASCADE'), primary_key=True),
        sa.Column('host_names', sa.String(200), nullable=False),
        sa.Column('reception_time', sa.Time(), nullable=True),
        sa.Column('dress_code', sa.Text(), nullable=True),
        sa.Column('parking', sa.Text(), nullable=True),
        sa.Column('menu_options', postgresql.JSONB(), nullable=False, server_default='[]'),
        sa.Column('rsvp_deadline', sa.Date(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )

    # SRS §4 INVITATIONS · P-41 · R2: sin hash hasta que confirma; una invitación por invitado
    op.alter_column('invitations', 'qr_code_hash', existing_type=sa.String(128), nullable=True)
    op.create_unique_constraint('uq_invitations_guest', 'invitations', ['guest_id'])

    # P-41: llave Ed25519 del pase por tenant (la privada cifrada con Fernet)
    op.add_column('tenants', sa.Column('pass_private_key_enc', sa.Text(), nullable=True))
    op.add_column('tenants', sa.Column('pass_public_key', sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column('tenants', 'pass_public_key')
    op.drop_column('tenants', 'pass_private_key_enc')
    op.drop_constraint('uq_invitations_guest', 'invitations', type_='unique')
    op.execute("DELETE FROM invitations WHERE qr_code_hash IS NULL")
    op.alter_column('invitations', 'qr_code_hash', existing_type=sa.String(128), nullable=False)
    op.drop_table('event_details')
    op.execute("ALTER TABLE guests DROP CONSTRAINT fk_guests_event_table")
    op.drop_table('event_tables')
    op.drop_index('uq_guests_event_phone', table_name='guests')
    for col in ('late_rsvp_tap', 'late_rsvp_at', 'menu_counts', 'party_size', 'group_name', 'needs_high_chair', 'allergies'):
        op.drop_column('guests', col)
    op.execute("DROP TYPE late_tap")
    op.execute("ALTER TABLE guests ALTER COLUMN rsvp_status DROP NOT NULL, ALTER COLUMN rsvp_status DROP DEFAULT")
    op.execute("ALTER TABLE guests ALTER COLUMN rsvp_status TYPE varchar(30) USING rsvp_status::text")
    op.execute("DROP TYPE rsvp_status")
