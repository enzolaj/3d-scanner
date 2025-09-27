% Sensor Calibration and Error Analysis
% This script fits a power function to sensor calibration data, plots the
% resulting curve alongside an error analysis, and calculates the average
% error of the fit against a separate set of test data. Both plots feature
% dual x-axes for Digital Reading and the corresponding Voltage.

%% --- 0. DATA AND CONSTANTS ---
% Array 1: Digital readings for creating the calibration curve
digital_reading_calib = [1008, 688.8, 535.5, 426.3, 363.3, 319.2, 285.6,...
    249.9, 224.7, 199.5, 182.7, 155.4, 140.7, 134.4, 123.9, 107.1, 102.9,...
    92.4, 84, 84];
% Array 2: Corresponding measured distances in inches for calibration
distance_inches_calib = [0.5, 1, 1.5, 2, 2.5, 3, 3.5, 4, 4.5, 5, 5.5, 6,...
    6.5, 7, 7.5, 8, 8.5, 9, 9.5, 10];
% Array 3: A separate set of digital readings to test the error
digital_reading_test = [100, 170, 310, 600, 950];
% Array 4: The corresponding measured distances for the test points
distance_inches_test = [10.75, 6.25, 3.25, 1.75, 1];

% Conversion factor from a 10-bit ADC reading (0-1023) to a 5V scale
DIGITAL_TO_VOLTAGE = 5.0 / 1023.0;

%% --- 1. POWER FUNCTION FIT ---
% A power function y = a*x^b is linearized by taking the natural log:
% log(y) = log(a) + b*log(x). This transforms the problem into fitting a
% line to the log-transformed data.
log_x = log(digital_reading_calib);
log_y = log(distance_inches_calib);

% Fit a 1st-degree polynomial (a line)
p = polyfit(log_x, log_y, 1);

% Extract coefficients for the original power function:
% p(1) is the slope 'b', p(2) is the y-intercept 'log(a)'
b = p(1);
a = exp(p(2));

% Display the resulting equation in the command window
fprintf('Fitted Power Function:\n');
fprintf('Distance = %.4f * (Digital Reading) ^ (%.4f)\n\n', a, b);

%% --- 2. GENERATE PLOTS ---
% --- First Figure: Calibration Curve ---
fig1 = figure('Name', 'Calibration Curve'); % Get handle to the figure
ax1 = gca; % Get handle to current axes
hold(ax1, 'on');

% Plot the original, discrete calibration data points
plot(ax1, digital_reading_calib, distance_inches_calib, 'o',...
    'MarkerEdgeColor', [0.2 0.65 0.83],...
    'MarkerFaceColor', [0.3 0.75 0.93],...
    'MarkerSize', 5,...
    'DisplayName', 'Measured Calibration Points');

% Generate points for a smooth fitted curve
x_fit = linspace(min(digital_reading_calib), max(digital_reading_calib), 200);
y_fit = a * x_fit .^ b;

% Plot the smooth fitted curve
plot(ax1, x_fit, y_fit, 'r-', 'LineWidth', 1.5, 'DisplayName', 'Fitted Curve');

% Formatting
title(ax1, {'Sensor Calibration Curve', '', ''});
xlabel(ax1, 'Digital Reading from Arduino');
ylabel(ax1, 'Distance (inches)');
legend(ax1, 'show', 'Location', 'northeast');
grid(ax1, 'on');
box(ax1, 'on');
hold(ax1, 'off');
addVoltageAxis(fig1, ax1, DIGITAL_TO_VOLTAGE); % Pass figure handle to function

% --- Second Figure: Residual Error Plot ---
fig2 = figure('Name', 'Error Analysis Plot'); % Get handle to the figure
ax2 = gca; % Get handle to current axes
hold(ax2, 'on');

% Calculate the predicted distances for the test points
predicted_distance_test = a * digital_reading_test .^ b;

% Plot the full calibration curve in the background for reference
plot(ax2, x_fit, y_fit, '-', 'LineWidth', 1.5, 'Color', [0.3 0.75 0.93], 'DisplayName', 'Calibration Curve');

% Plot the actual, measured test points
plot(ax2, digital_reading_test, distance_inches_test, 'm*',...
    'MarkerSize', 8,...
    'LineWidth', 1,...
    'DisplayName', 'Actual Distances (Test Points)');

% Plot the corresponding predicted points that lie on the curve
plot(ax2, digital_reading_test, predicted_distance_test, 'k+',...
    'MarkerSize', 8,...
    'LineWidth', 1.5,...
    'DisplayName', 'Predicted Distances');

% Formatting
title(ax2, {'Error Analysis vs. Test Points', '', ''});
xlabel(ax2, 'Digital Reading from Arduino');
ylabel(ax2, 'Distance (inches)');
legend(ax2, 'show', 'Location', 'northeast');
grid(ax2, 'on');
box(ax2, 'on');
hold(ax2, 'off');
addVoltageAxis(fig2, ax2, DIGITAL_TO_VOLTAGE); % Pass figure handle to function

%% --- 3. CALCULATE AND DISPLAY AVERAGE ERROR ---
% The error is the absolute difference between actual and predicted values
errors = abs(distance_inches_test - predicted_distance_test);
average_error = mean(errors);

% Display the average error in the command window
fprintf('Error Analysis:\n');
fprintf('The average error across the %d test points is: %.4f inches\n', length(digital_reading_test), average_error);

%% --- HELPER FUNCTION (NOW WITH RESIZE CALLBACK) ---
function addVoltageAxis(parent_fig, primary_ax, conversion_factor)
    % Creates a secondary x-axis for voltage that remains synchronized
    % with the primary axis during window resizing.
    
    % 1. Get initial properties from the primary axis
    digital_limits = get(primary_ax, 'XLim');
    digital_ticks = get(primary_ax, 'XTick');
    
    % 2. Create the invisible secondary axis
    ax_top = axes('Parent', parent_fig, ...
                  'Position', get(primary_ax, 'Position'), ...
                  'XAxisLocation', 'top', ...
                  'YAxisLocation', 'right', ...
                  'Color', 'none', ...
                  'YTick', [], ...
                  'Box', 'off');
              
    % 3. Configure the secondary axis
    set(ax_top, 'XLim', digital_limits);
    set(ax_top, 'XTick', digital_ticks);
    voltage_labels = arrayfun(@(x) sprintf('%.2f', x * conversion_factor), digital_ticks, 'UniformOutput', false);
    set(ax_top, 'XTickLabel', voltage_labels);
    xlabel(ax_top, 'Voltage (V)');
    
    % 4. Link the axes so they zoom and pan together
    linkaxes([primary_ax, ax_top], 'x');
    
    % 5. Define the nested callback function for resizing
    %    This function can see primary_ax and ax_top from the parent scope.
    function alignAxesCallback(~, ~)
        set(ax_top, 'Position', get(primary_ax, 'Position'));
    end
    
    % 6. Attach the callback to the figure's SizeChangedFcn property
    %    This ensures the axes are realigned every time the window is resized.
    set(parent_fig, 'SizeChangedFcn', @alignAxesCallback);
end

