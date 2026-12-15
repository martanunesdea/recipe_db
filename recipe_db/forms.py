from typing import Text
from flask_wtf import FlaskForm
from flask_wtf.file import FileAllowed, FileField
from wtforms import TextAreaField, StringField, PasswordField, BooleanField, SubmitField
from wtforms.validators import DataRequired, Length, Optional, URL

class LoginForm(FlaskForm):
    username = StringField('Username', validators=[DataRequired()])
    password = PasswordField('Password', validators=[DataRequired()])
    remember_me = BooleanField('Remember Me')
    submit = SubmitField('Sign In')


class PostForm(FlaskForm):
    title = StringField('Title', validators=[
        DataRequired(), Length(min=1, max=120)])
    ingredients = TextAreaField('Ingredients', validators=[
        DataRequired(), Length(min=3, max=10000)])
    instructions = TextAreaField('Instructions', validators=[
        DataRequired(), Length(min=3, max=10000)])
    tags = StringField('Tags', validators=[
        DataRequired(), Length(min=3, max=500)])
    submit = SubmitField('Submit')


class ImportForm(FlaskForm):
    """Fill the new-recipe form from a recipe web page (see recipe_scraper/)."""
    url = StringField('Recipe link', validators=[Optional(), URL(message='Enter a full link, starting with https://')])
    page = FileField('or a saved web page', validators=[
        Optional(), FileAllowed(['html', 'htm'], 'Choose a .html file saved from your browser')])
    submit = SubmitField('Import')
