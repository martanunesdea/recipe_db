from flask import (
    Blueprint, flash, g, redirect, render_template, request, url_for
)
from werkzeug.exceptions import abort

from recipe_db.auth import login_required
from .recipe import recipe_get_all, recipe_add, recipe_get_one
from .recipe import recipe_delete, recipe_update, recipe_lookup_id, recipe_search, recipe_get_popular_tags
bp = Blueprint('home', __name__)
from recipe_db.forms import ImportForm, PostForm
from recipe_scraper import FetchError, RecipeNotFound, build_recipe, parse

MAX_SAVED_PAGE_BYTES = 10 * 1024 * 1024

@bp.route('/')
def index():
    recipes = recipe_get_all()
    tags = recipe_get_popular_tags()
    return render_template('recipes/index.html', recipes=recipes, filter_words=tags)


@bp.route('/create', methods=('GET', 'POST'))
@login_required
def create():
    form = PostForm()

    if form.validate_on_submit():
        error = recipe_add(form.data)
        if error is None:
            flash('Your post is now live!')
            return redirect(url_for('home.index'))
        else:
            flash(error)
    
    return render_template('recipes/create.html', form=form, import_form=ImportForm())


@bp.route('/create/import', methods=('POST',))
@login_required
def import_recipe():
    """Parse a recipe from a link or a saved page and pre-fill the new-recipe form."""
    import_form = ImportForm()
    empty_form = PostForm(formdata=None)

    def show_error(message):
        flash(message)
        return render_template('recipes/create.html', form=empty_form, import_form=import_form)

    if not import_form.validate_on_submit():
        errors = import_form.url.errors + import_form.page.errors
        return show_error(errors[0] if errors else 'Something went wrong, please try again.')

    url = (import_form.url.data or '').strip()
    upload = import_form.page.data
    try:
        if upload:
            data = upload.read(MAX_SAVED_PAGE_BYTES + 1)
            if len(data) > MAX_SAVED_PAGE_BYTES:
                return show_error('That file is too large to be a saved recipe page.')
            recipe = build_recipe(data.decode('utf-8', errors='replace'), url=url)
        elif url:
            recipe = parse(url, public_only=True)
        else:
            return show_error('Paste a recipe link, or choose a saved web page.')
    except (FetchError, RecipeNotFound) as err:
        return show_error(str(err))

    fields = recipe.to_app_form()
    fields['tags'] = ', '.join(recipe.tags)
    form = PostForm(formdata=None, data=fields)
    return render_template('recipes/create.html', form=form, import_form=ImportForm(formdata=None),
                           imported=recipe)


@bp.route('/filter_recipes/<string:filter>')
def filter_recipes(filter):
    if filter == "reset":
        recipes = recipe_get_all()
    else:
        recipes = recipe_search(filter, by_tag=True)
    
    tags = recipe_get_popular_tags()
    return render_template('recipes/index.html', recipes=recipes, filter_words=tags)


@bp.route('/<int:id>/update', methods=('GET', 'POST'))
@login_required
def update(id):
    recipe = recipe_lookup_id(id)

    if request.method == 'POST':
        error = recipe_update(id, request.form)
        if error is None:
            return redirect(url_for('home.view_full_details', id=id))
        else:
            flash(error)
    
    return render_template('recipes/update.html', post=recipe)

@bp.route('/<int:id>/view_full_details', methods=('GET',))
def view_full_details(id):
    title, ingredients, instructions, tags = recipe_get_one(id)
    if tags is None:
        tags = []
    return render_template('recipes/view_full_details.html', id=id, title=title, ingredients=ingredients, instructions=instructions, tags=tags)


@bp.route('/<int:id>/delete', methods=('POST',))
@login_required
def delete(id):
    error = recipe_delete(id)
    if error is None:
        return redirect(url_for('home.index'))
    else: 
        flash(error)
        return redirect(url_for('home.view_full_details', id=id))

@bp.route('/search/<string:query>', methods=('GET', 'POST',))
def search(query):
    term = request.args.get("q")
    recipes = recipe_search(term)
    tags = recipe_get_popular_tags()
    return render_template('recipes/index.html', recipes=recipes, filter_words=tags)
