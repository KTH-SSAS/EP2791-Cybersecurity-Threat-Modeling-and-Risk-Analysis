import tkinter as tk
from general_gui import GUIBlock, GUIModelingBlock
from buttons_gui import TouchButton, RadioButton, ToggleButton
from helper_functions_general import convert_value_to_string, convert_string_to_value, convert_grid_coordinate_to_actual, convert_actual_coordinate_to_grid, get_font, delete_all
from default_coordinate_functions import get_options_coordinate
from pressable_entry import PressableEntry
from config import *

class Options:
    """
    Manages the options that pops up when editing an object
    """
    def __init__(self, model, view, rows, columns, text):
        self.__model = model
        self.__view = view
        
        width = columns * OPTIONS_GRID_WIDTH
        height = rows * OPTIONS_GRID_HEIGHT
        
        canvas_width, canvas_height = convert_actual_coordinate_to_grid(settings.get_canvas_width(), settings.get_canvas_height(), LENGTH_UNIT)
        
        self.__x, self.__y = get_options_coordinate(LENGTH_UNIT) # Uses LENGTH_UNIT as zoom is ignored
        self.__x -= width / 2
        self.__y += OPTIONS_GRID_HEIGHT # Account for title
        
        actual_x1, actual_y1 = convert_grid_coordinate_to_actual(self.__x, self.__y, LENGTH_UNIT)
        actual_x2, actual_y2 = convert_grid_coordinate_to_actual(self.__x+width, self.__y+height, LENGTH_UNIT)
        
        self.__background_rect = view.get_canvas().create_rectangle(actual_x1, actual_y1, actual_x2, actual_y2, width=OUTLINE_WIDTH, outline=OUTLINE_COLOR, fill=OPTIONS_BACKGROUND_COLOR, tags=(TAG_OPTIONS_BACKGROUND,))
        self.__background_block = GUIBlock(model, view, [self.__background_rect], self.__x, self.__y, width, height, ignore_zoom=True)
        
        self.add_label(-1, columns/2-0.5, f"Options: {text}", color=OPTIONS_TITLE_COLOR) # Title
        self.add_button(rows, columns/2-0.5, "Close", self.delete) # Close button
        
        self.__background_block.highlight(HIGHLIGHT_OPTIONS, highlight_border_width=2*HIGHLIGHT_BORDER_WIDTH, highlight_tags=(TAG_OPTIONS_HIGHLIGHT))
        
        view.set_currently_open_options(self)
        
    @staticmethod
    def view(model, view):
        """
        Options for configuration and setup views
        """
        from setup_view import SetupView
        
        is_setup_view = isinstance(view, SetupView)
        
        if is_setup_view:
            columns = 5
        else:
            columns = 3
        
        options = Options(model, view, 3, columns, "View")
        
        entry_text = tk.StringVar()
        options.add_entry(0, 0, "Name:", view.get_name(), lambda: view.set_name(entry_text.get()), entry_text)
        
        options.add_move_buttons(0, 1, "Move view button:", lambda: model.swap_view_places(view, True), lambda: model.swap_view_places(view, False))
        
        current_column = 2
        
        if is_setup_view:
            options.add_label(0, current_column, "Copy view:")
            options.add_button(1, current_column, "Copy", lambda: view.create_copy())
            
            current_column += 1
            
            options.add_label(0, current_column, "Exclude view from calculations:")
            options.add_toggle_button(1, current_column, "Exclude", view.is_excluded(), lambda: view.set_excluded(True), lambda: view.set_excluded(False))
            
            current_column += 1
            
        options.add_label(0, current_column, "Delete view:")
        options.add_button(1, current_column, "Delete", lambda: model.delete_view(view))
        
    @staticmethod
    def settings(model, view):
        """
        Options for general settings to the program
        """
        options = Options(model, view, 5, 3, "General settings")
        
        entry_text = tk.StringVar()
        options.add_entry(0, 0, "Number of samples when sampling distributions:", settings.get_num_samples(), lambda: set_num_samples(entry_text.get()), entry_text)
        
        options.add_label(0, 1, "Warn for duplicate class instance names:")
        options.add_toggle_button(1, 1, "Print warnings", settings.warns_duplicate_names(), lambda: settings.set_warn_duplicate_names(True), lambda: settings.set_warn_duplicate_names(False))

        options.add_label(2, 0, "Distribution result percentiles (applies on Calculate):")
        initial_percentile_button = options.add_radio_button(
            3, 0, "P0 / P50 / P100", settings.get_percentile_range() == 0,
            lambda: settings.set_percentile_range(0)
        )
        options.add_linked_radio_button(
            initial_percentile_button, "P5 / P50 / P95", settings.get_percentile_range() == 5,
            lambda: settings.set_percentile_range(5)
        )

        options.add_label(2, 1, "Attack-event PoS calculation (applies on Calculate):")
        initial_pos_button = options.add_radio_button(
            3, 1, "Single success ratio", settings.get_pos_calculation_mode() == "ratio",
            lambda: settings.set_pos_calculation_mode("ratio")
        )
        options.add_linked_radio_button(
            initial_pos_button, "Conditional PoS distribution", settings.get_pos_calculation_mode() == "distribution",
            lambda: settings.set_pos_calculation_mode("distribution")
        )

        seed_text = tk.StringVar()
        current_seed = settings.get_random_seed()
        options.add_entry(0, 2, "Random seed (empty: new results each Calculate):", "" if current_seed is None else current_seed, lambda: set_random_seed(seed_text.get()), seed_text)

        options.add_label(2, 2, "Show model warnings after Calculate:")
        options.add_toggle_button(3, 2, "Show warnings", settings.shows_model_warnings(), lambda: settings.set_show_model_warnings(True), lambda: settings.set_show_model_warnings(False))
        
    @staticmethod
    def configuration_class(model, view, configuration_class_gui, configuration_views):
        """
        Options for configuration classes
        """
        options = Options(model, view, max(2, 1+len(configuration_views)), 2, "Class")
        
        entry_text = tk.StringVar()
        options.add_entry(0, 0, "Name:", configuration_class_gui.get_name(), lambda: configuration_class_gui.set_name(entry_text.get()), entry_text)
        
        options.add_label(0, 1, "Add linked copy to metamodel view:")
        
        # Buttons to create a linked copy in each respective configuration view
        for i, configuration_view in enumerate(configuration_views):
            link_button = options.add_button(i+1, \
                                             1, \
                                             configuration_view.get_name(), \
                                             lambda configuration_view=configuration_view: model.create_linked_configuration_class_gui(configuration_class_gui, configuration_view))
            
    @staticmethod
    def configuration_attribute(model, view, configuration_class_gui, configuration_attribute_gui):
        """
        Options for configuration attributes
        """
        value_type = configuration_attribute_gui.get_configuration_attribute().get_value_type()
        
        options = Options(model, view, max(2, 1+len(VALUE_TYPES)), 4, "Attribute")
        
        entry_text = tk.StringVar()
        options.add_entry(0, 0, "Name:", configuration_attribute_gui.get_name(), lambda: configuration_attribute_gui.set_name(entry_text.get()), entry_text)
        
        options.add_move_buttons(0, 1, "Move view button", \
                                 lambda: configuration_class_gui.swap_attribute_places(configuration_attribute_gui, True), \
                                 lambda: configuration_class_gui.swap_attribute_places(configuration_attribute_gui, False))
        
        options.add_label(0, 2, "Value type:")
        initial_radio_button = None
        
        for i, value_type in enumerate(VALUE_TYPES):
            text = value_type.explaination()
            is_selected = value_type == configuration_attribute_gui.get_value_type()
            
            if i == 0:
                initial_radio_button = options.add_radio_button(1, 2, text, is_selected, lambda value_type=value_type: configuration_attribute_gui.set_value_type(value_type))
            else:
                options.add_linked_radio_button(initial_radio_button, text, is_selected, lambda value_type=value_type: configuration_attribute_gui.set_value_type(value_type))
                
        options.add_label(0, 3, "Hide from system views:")
        options.add_toggle_button(1, 3, "Hide", configuration_attribute_gui.is_hidden(), \
                                                                 lambda: configuration_attribute_gui.set_hidden(True), \
                                                                 lambda: configuration_attribute_gui.set_hidden(False))
        
    @staticmethod
    def configuration_input(model, view, configuration_input):
        """
        Options for configuration inputs
        """
        options = Options(model, view, max(1+len(CALCULATION_TYPES), 2), 3, "Input")
        
        options.add_label(0, 0, "Operation:")
        
        for i, calculation_type in enumerate(CALCULATION_TYPES):
            text = calculation_type.explaination()
            is_selected = calculation_type == configuration_input.get_calculation_type()
            
            if i == 0:
                initial_radio_button = options.add_radio_button(1, 0, text, is_selected, lambda calculation_type=calculation_type: configuration_input.set_calculation_type(calculation_type))
            else:
                options.add_linked_radio_button(initial_radio_button, text, is_selected, lambda calculation_type=calculation_type: configuration_input.set_calculation_type(calculation_type))
                
        # Add an entry field where the input scalar is specified, and set its default value
        attached_configuration_attribute_gui = configuration_input.get_attached_configuration_attribute_gui()
        
        if attached_configuration_attribute_gui != None:
            text_scalar = convert_value_to_string((attached_configuration_attribute_gui.get_input_scalar(),))
            text_offset = convert_value_to_string((attached_configuration_attribute_gui.get_input_offset(),))
        else:
            text_scalar = "1"
            text_offset = "0"
            
        entry_text_scalar = tk.StringVar()
        options.add_entry(0, 1, "Scalar (float or integer):", text_scalar, lambda: set_configuration_scalar(configuration_input, entry_text_scalar.get()), entry_text_scalar)
        
        entry_text_offset = tk.StringVar()
        options.add_entry(0, 2, "Offset (float or integer):", text_offset, lambda: set_configuration_offset(configuration_input, entry_text_offset.get()), entry_text_offset)
        
    @staticmethod
    def setup_class(model, view, setup_class_gui, setup_views):
        """
        Options for setup classes
        """
        options = Options(model, view, max(2, 1+len(setup_views)), 2, "Class")
        
        entry_text = tk.StringVar()
        options.add_entry(0, 0, "Name:", setup_class_gui.get_name(), lambda: setup_class_gui.set_name(entry_text.get()), entry_text)
        
        options.add_label(0, 1, "Add linked copy to system view:")
        
        # Buttons to create a linked copy in each respective setup view
        for i, setup_view in enumerate(setup_views):
            link_button = options.add_button(i+1, \
                                             1, \
                                             setup_view.get_name(), \
                                             lambda setup_view=setup_view: model.create_linked_setup_class_gui(setup_class_gui, setup_view))

    @staticmethod
    def setup_attribute(model, view, setup_attribute_gui):
        """Offer distribution templates and plots where applicable."""
        if setup_attribute_gui.supports_user_override():
            from tkinter import messagebox

            options = Options(model, view, 5, 2, "Probability override")
            entry_text = tk.StringVar()
            initial_text = setup_attribute_gui.get_user_override_text() or "0.5"
            options.add_entry(
                0,
                0,
                "Scalar or distribution override:",
                initial_text,
                lambda: None,
                entry_text,
            )

            options.add_label(0, 1, "Examples (select, then apply):")
            options.add_button(1, 1, "Scalar: 0.35", lambda: entry_text.set("0.35"))
            options.add_button(
                2,
                1,
                "Triangular: 0.1 / 0.3 / 0.6",
                lambda: entry_text.set("triangular / 0.1 / 0.3 / 0.6"),
            )

            def apply_override():
                try:
                    setup_attribute_gui.set_user_override_text(entry_text.get())
                except (TypeError, ValueError) as error:
                    messagebox.showerror("Invalid probability override", str(error))

            options.add_button(2, 0, "Apply override", apply_override)
            options.add_button(3, 0, "Use calculated value", setup_attribute_gui.reset_user_override)
            options.add_button(3, 1, "Plot distribution", setup_attribute_gui.plot_distribution)
            options.add_label(4, 0, "Distribution samples are clipped to [0, 1].")
            options.add_label(4, 1, "Overrides are stored when the model is saved.")
            return options

        has_templates = setup_attribute_gui.has_manually_entered_value() and \
                        setup_attribute_gui.supports_distribution_templates()
        can_plot = setup_attribute_gui.can_plot_distribution()
        distributions = (
            ("Fixed\nvalue", "1"),
            ("Uniform\nmin / max", "uniform / 0 / 1"),
            ("Triangular\nmin / mode / max", "triangular / 0 / 0.5 / 1"),
            ("Normal (truncated at 0)\nmean / standard deviation", "normal / 1 / 0.2"),
            ("Lognormal\nmedian / geometric std. dev.", "lognormal / 1 / 1.5"),
            ("Exponential\nmean", "exponential / 1"),
            ("Shifted example\nfixed value + distribution", "1 + lognormal / 5 / 2"),
        )
        columns = min(3, len(distributions)) if has_templates else 1
        template_rows = 2 * ((len(distributions) + columns - 1) // columns) if has_templates else 0
        rows = template_rows + int(can_plot) if has_templates else 1
        options = Options(model, view, rows, columns, "Distribution")

        if has_templates:
            for index, (label, template) in enumerate(distributions):
                row = 2 * (index // columns)
                column = index % columns
                options.add_label(row, column, label)
                options.add_button(row + 1, column, "Use", lambda template=template: setup_attribute_gui.set_distribution_template(template))

        if can_plot:
            plot_row = template_rows if has_templates else 0
            options.add_button(plot_row, 0, "Plot distribution", setup_attribute_gui.plot_distribution)

        return options
            
    @staticmethod
    def connection(model, view, connection):
        """
        Options for connections between blocks in configuration views
        """
        options = Options(model, view, 1, 1, "Connection")
        options.add_toggle_button(0, 0, "External connection", connection.is_external(), lambda: connection.set_external(True), lambda: connection.set_external(False))
        
    def get_grid_coordinate(self, row, column):
        """
        Returns the grid coordinate that is represented by the top left square in the specified row and column
        """
        x = self.__x + column * OPTIONS_GRID_WIDTH
        y = self.__y + row * OPTIONS_GRID_HEIGHT
        
        return x, y
        
    def add_label(self, row, column, text, color=OPTIONS_HEADER_COLOR):
        """
        Adds a text fields
        """
        position = self.get_grid_coordinate(row, column)
        self.__background_block.add_attached_block(GUIModelingBlock(self.__model, self.__view, text, OPTIONS_GRID_WIDTH, OPTIONS_GRID_HEIGHT, color, position=position, ignore_zoom=True, tags_rect=(TAG_OPTIONS,), tags_text=(TAG_OPTIONS_TEXT,)))
        
    def add_entry(self, row, column, text, default_text, command, entry_text=None):
        """
        Adds a field for entrering text with a text field above that explains what should be entered
        """
        self.add_label(row, column, text)
        
        x, y = self.get_grid_coordinate(row+1, column)
        self.__background_block.add_attached_block(PressableEntry(self.__model, self.__view, x, y, OPTIONS_GRID_WIDTH, OPTIONS_GRID_HEIGHT, command, text=default_text, entry_text=entry_text, ignore_zoom=True, tags_rect=(TAG_OPTIONS,), tags_text=(TAG_OPTIONS_TEXT,)))
        
    def add_button(self, row, column, text, command):
        """
        Adds a pressable button
        """
        x, y = self.get_grid_coordinate(row, column)
        self.__background_block.add_attached_block(TouchButton.options(self.__model, self.__view, text, x, y, OPTIONS_BUTTON_COLOR, command))
        
    def add_move_buttons(self, row, column, text, command_up, command_down):
        """
        Adds buttons to change the order of objects
        """
        self.add_label(row, column, text)
        self.add_button(row+1, column, "Up", command_up)
        self.add_button(row+2, column, "Down", command_down)
        
    def add_radio_button(self, row, column, text, is_selected, command):
        """
        Adds a new unlinked radio button
        """
        x, y = self.get_grid_coordinate(row, column)
        radio_button = RadioButton.options(self.__model, self.__view, text, x, y, OPTIONS_BUTTON_COLOR, is_selected, command)
        self.__background_block.add_attached_block(radio_button)
        
        return radio_button
        
    def add_linked_radio_button(self, existing_radio_button, text, is_selected, command):
        """
        Adds a new linked radio button, where any other linked one will be unselected if this is selected or vice versa
        """
        self.__background_block.add_attached_block(existing_radio_button.create_linked_radio_button(text, is_selected, command))
        
    def add_toggle_button(self, row, column, text, is_selected, command_select, command_unselect):
        """
        Adds a toggable button (on or off state)
        """
        x, y = self.get_grid_coordinate(row, column)
        self.__background_block.add_attached_block(ToggleButton.options(self.__model, self.__view, text, x, y, OPTIONS_BUTTON_COLOR, is_selected, command_select, command_unselect))
        
    def move(self, move_x, move_y):
        """
        Moves the option window
        """
        self.__background_block.move_block(move_x, move_y)
        
    def delete(self):
        self.__background_block.delete()
        self.__view.reset_currently_open_options()
        
def set_configuration_scalar(configuration_input, input_scalar_string):
    try:
        input_scalar = convert_string_to_value(input_scalar_string)[0]
    except:
        input_scalar = 1
        
    configuration_input.set_input_scalar(input_scalar)
    
def set_configuration_offset(configuration_input, input_offset_string):
    try:
        input_offset = convert_string_to_value(input_offset_string)[0]
    except:
        input_offset = 0
        
    configuration_input.set_input_offset(input_offset)
    
def set_random_seed(random_seed_string):
    try:
        settings.set_random_seed(random_seed_string)
    except ValueError:
        settings.set_random_seed(None)

def set_num_samples(num_samples_string):
    try:
        settings.set_num_samples(num_samples_string)
    except:
        settings.set_num_samples(1)
