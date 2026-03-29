import os
from datetime import date as _date
from flask import Flask
from models import init_db


def create_app():
    app = Flask(__name__)
    app.config['SECRET_KEY'] = 'dev-secret-change-in-production'
    app.config['GOOGLE_MAPS_API_KEY'] = os.environ.get('GOOGLE_MAPS_API_KEY', '')

    from routes.jobs import jobs_bp
    from routes.customers import customers_bp
    from routes.regions import regions_bp
    from routes.parts import parts_bp
    from routes.calendar import calendar_bp
    from routes.invoice import invoice_bp

    app.register_blueprint(jobs_bp)
    app.register_blueprint(customers_bp)
    app.register_blueprint(regions_bp)
    app.register_blueprint(parts_bp)
    app.register_blueprint(calendar_bp)
    app.register_blueprint(invoice_bp)

    def _fmt_date(value, fmt='full'):
        """
        Convert an ISO date string or date object to a human-readable string.
        fmt='full'  → 'Monday 7 April 2026'
        fmt='short' → 'Mon 7 Apr 2026'
        """
        if not value:
            return '—'
        if isinstance(value, str):
            try:
                from datetime import datetime
                value = datetime.strptime(value[:10], '%Y-%m-%d').date()
            except ValueError:
                return value
        if fmt == 'short':
            return value.strftime('%a %-d %b %Y')
        return value.strftime('%A %-d %B %Y')

    app.jinja_env.filters['fmt_date'] = _fmt_date

    # Make API key available to all templates without passing it manually
    @app.context_processor
    def inject_globals():
        return {
            'google_maps_api_key': app.config['GOOGLE_MAPS_API_KEY'],
        }

    with app.app_context():
        init_db()
        from seed import seed_data
        seed_data()

    return app


if __name__ == '__main__':
    app = create_app()
    app.run(debug=True)
