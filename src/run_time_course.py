"""Run a basic time-course simulation as a standalone script."""

import argparse
import csv
from pathlib import Path
import matplotlib.pyplot as plt
import numpy as np
from basico import *
import scipy.constants as constants

# Default environment conditions
PRESSURE = 1.0 # atm
TEMPERATURE = 298.15 # Kelvin
TIME_DURATION = 3600.0 # seconds
PLOT_TIME_HOURS_THRESHOLD = 6 * 60 * 60  # seconds; longer runs plot in hours


def resolve_user_path(path_str: str, project_root: Path) -> Path:
    """Resolve a CLI or config path: absolute paths unchanged; relative paths under project_root."""
    path = Path(path_str).expanduser()
    return path

def convert_energy_KcalMolToJouleMol(energy_KcalMol: float) -> float:
    '''Convert energy from kcal/mol to Joule/mol.
    
    Args:
        energy_KcalMol: The energy in kcal/mol.
    
    Returns:
        The energy in Joule/mol.
    '''
    return energy_KcalMol * 4184.0


def caclulate_rate_constant(activation_energy: float, temperature: float = TEMPERATURE) -> float:
    '''Calculate the rate constant for a reaction using the Eyring-Polanyi equation.
    
    Args:
        activation_energy: The activation energy of the reaction in J/mol.
        temperature: The temperature in Kelvin.
    
    Returns:
        The rate constant in 1/s.
    '''
    # Eyring-Polanyi: k = (k_B * T / h) * exp(-DeltaG‡ / (R * T))
    pre_exponential = (constants.k * temperature) / constants.h
    result = pre_exponential * np.exp(-activation_energy / (constants.R * temperature))
    return result


def calculate_activation_energy(rate_constant: float, temperature: float = TEMPERATURE) -> float:
    """Calculate activation energy (J/mol) from a rate constant using Eyring-Polanyi."""
    if rate_constant <= 0.0:
        raise ValueError("rate_constant must be > 0 for logarithm in Eyring-Polanyi inversion.")

    pre_exponential = (constants.k * temperature) / constants.h
    return -constants.R * temperature * np.log(rate_constant / pre_exponential)


def build_model_from_reactions_csv(reactions_csv: str, model_name: str = "microkinetic_model", temperature: float = TEMPERATURE) -> None:
    csv_path = Path(reactions_csv)
    new_model(name=model_name)
    with csv_path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        if not reader.fieldnames or "reaction" not in reader.fieldnames:
            raise ValueError(
                "CSV must contain a 'reaction' column as its first field."
            )
        for line_number, row in enumerate(reader, start=1):
            reaction_scheme = (row.get("reaction") or "").strip()
            direct_activation_energy = convert_energy_KcalMolToJouleMol(float(row.get("dir_G") or "0.0"))
            reverse_activation_energy = convert_energy_KcalMolToJouleMol(float(row.get("inv_G") or "0.0"))
            if not reaction_scheme:
                continue
            reaction_name = f"rxn_{line_number:04d}"
            add_reaction(reaction_name, reaction_scheme)
            set_reaction_parameters(f'({reaction_name}).k1', value=caclulate_rate_constant(direct_activation_energy, temperature))
            set_reaction_parameters(f'({reaction_name}).k2', value=caclulate_rate_constant(reverse_activation_energy, temperature))


def set_initial_concentrations() -> None:
    species_df = get_species()
    for species_name, _ in species_df.iterrows():
        set_species(str(species_name), initial_concentration=0.0)


def alter_initial_concentrations(concentrations_csv: str) -> None:
    csv_path = Path(concentrations_csv)
    with csv_path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        for line_number, row in enumerate(reader, start=1):
            species_name = row.get("species")
            initial_concentration = float(row.get("initial_concentration") or "0.0")
            set_species(species_name, initial_concentration=initial_concentration)


def resolve_plot_species_selection(show_plot_args: list[str], project_root: Path) -> list[str] | None:
    """Resolve optional species selection for plotting.

    Returns None when all species should be plotted.
    """
    if not show_plot_args:
        return None

    if len(show_plot_args) == 1:
        candidate = Path(show_plot_args[0])
        if candidate.exists() and candidate.is_file():
            species_names: list[str] = []
            with candidate.open("r", encoding="utf-8", newline="") as handle:
                reader = csv.reader(handle)
                for row in reader:
                    if row and row[0].strip():
                        species_names.append(row[0].strip())
            return species_names

    return [name.strip() for name in show_plot_args if name.strip()]


def print_reaction_rate_table(temperature: float = TEMPERATURE) -> None:
    """Print a table with reaction name, scheme and mapped kinetic constants."""
    reactions_df = get_reactions()
    rows: list[tuple[str, str, str]] = []

    for reaction_name, reaction_row in reactions_df.iterrows():
        scheme = str(reaction_row.get("scheme", ""))
        mapping = get_reaction_mapping(reaction_name)
        k_entries = []
        if isinstance(mapping, dict):
            for key in sorted(mapping):
                if str(key).startswith("k"):
                    value = mapping[key]
                    if isinstance(value, (int, float, np.floating)):
                        formatted_value = f"{float(value):.2e}"
                    else:
                        formatted_value = str(value)
                    k_entries.append(f"{key}={formatted_value}")
        k_values = ", ".join(k_entries) if k_entries else "-"
        rows.append((str(reaction_name), scheme, k_values))

    headers = ("reaction_name", "scheme", f"k_values (T={temperature} K)")
    widths = [
        max(len(headers[0]), *(len(row[0]) for row in rows)) if rows else len(headers[0]),
        max(len(headers[1]), *(len(row[1]) for row in rows)) if rows else len(headers[1]),
        max(len(headers[2]), *(len(row[2]) for row in rows)) if rows else len(headers[2]),
    ]

    line = f"+-{'-' * widths[0]}-+-{'-' * widths[1]}-+-{'-' * widths[2]}-+"
    print(line)
    print(
        f"| {headers[0].ljust(widths[0])} | {headers[1].ljust(widths[1])} | {headers[2].ljust(widths[2])} |"
    )
    print(line)
    for reaction_name, scheme, k_values in rows:
        print(
            f"| {reaction_name.ljust(widths[0])} | {scheme.ljust(widths[1])} | {k_values.ljust(widths[2])} |"
        )
    print(line)


def main() -> None:
    parser = argparse.ArgumentParser(description="Build and simulate a microkinetic COPASI model from a reaction network.")
    parser.add_argument(
        "-t",
        "--temp",
        type=float,
        default=TEMPERATURE,
        help=f"Temperature in Kelvin (default: {TEMPERATURE}).",
    )
    parser.add_argument(
        "-d",
        "--duration",
        type=float,
        default=TIME_DURATION,
        help=f"Simulation time duration in seconds (default: {TIME_DURATION}).",
    )
    parser.add_argument(
        "-r",
        "--reaction_network",
        type=str,
        default="reactions.csv",
        help="Reaction network CSV path (default: reactions.csv).",
    )
    parser.add_argument(
        "-c",
        "--concentrations",
        type=str,
        default=None,
        help=f"Concentrations file (default: none). If no file is provided, or if a species is not found in the file, the initial concentrations will be set to 0.0 for all species.",
    )
    parser.add_argument(
        "--show-plot",
        nargs="*",
        metavar="SPECIES_OR_FILE",
        default=None,
        help=(
            "Display the time-course plot. "
            "Without values, plot all species. "
            "With values, interpret as either species names to include "
            "or a file path containing one species name per row."
        ),
    )
    parser.add_argument(
        "--save-plot",
        type=str,
        metavar="filename",
        help='Save the time-course plot to the given filename (e.g. "time_course_plot.png").',
    )
    parser.add_argument(
        "--save-plot-data",
        type=str,
        metavar="filename",
        help='Save the time-course results to the given filename (e.g. "time_course_results.csv").',
    )
    parser.add_argument(
        "--save-model",
        type=str,
        metavar="filename",
        help='Save the COPASI model to the given filename (e.g. "microkinetic_model.cps").',
    )
    args = parser.parse_args()

    temperature = args.temp
    time_duration = args.duration

    #
    # Build the model
    #
    project_root = Path(__file__).resolve().parents[1]
    reactions_csv = resolve_user_path(args.reaction_network, project_root)

    print(f"Building model from: {reactions_csv}")
    build_model_from_reactions_csv(str(reactions_csv), temperature=temperature)

    set_initial_concentrations()
    if args.concentrations:
        concentrations_csv = resolve_user_path(args.concentrations, project_root)
        print(f"Setting initial concentrations from: {concentrations_csv}")
        alter_initial_concentrations(str(concentrations_csv))

    print(f"Model: {get_model_name()}")
    print_reaction_rate_table(temperature=temperature)
    print(" ")
    print(get_species()[['initial_concentration']])
    print(" ")

    #
    # Run the time-course simulation
    #
    print(f"Running time-course simulation for {time_duration} seconds...")
    
    df = run_time_course(duration=time_duration)

    #
    # Save the time-course results
    #
    if args.save_model:
        model_file = resolve_user_path(args.save_model, project_root)
        save_model(str(model_file))
        print(f"Saved model to: {model_file}")

    y_columns = resolve_plot_species_selection(args.show_plot, project_root) if args.show_plot is not None else None
    plot_df = df.copy()
    time_values = plot_df.index.to_numpy(dtype=float)
    use_hours = float(np.nanmax(time_values)) > PLOT_TIME_HOURS_THRESHOLD
    if use_hours:
        plot_df.index = time_values / 3600.0
        time_label = "Time (h)"
    else:
        time_label = "Time (s)"

    if y_columns:
        missing_columns = [col for col in y_columns if col not in plot_df.columns]
        if missing_columns:
            raise ValueError(f"Requested species not present in time-course output: {missing_columns}")
        ax = plot_df.plot(y=y_columns)
    else:
        ax = plot_df.plot()

    ax.set_xlabel(time_label)
    ax.set_ylabel("Concentration (mol/l)")
    ax.grid(True, alpha=0.3)

    # Keep solid lines for the first color cycle, then use dashed lines.
    colors = plt.rcParams["axes.prop_cycle"].by_key().get("color", [])
    n_colors = len(colors) if colors else 1
    for i, line in enumerate(ax.get_lines()):
        line.set_linestyle("-" if i < n_colors else "--")
    # Rebuild legend so it reflects updated line styles.
    if ax.get_legend() is not None:
        ax.legend()

    if args.show_plot is not None or (not args.save_plot and not args.save_plot_data):
        print("Showing time course plot...(close the plot to continue)")
        plt.show()

    if args.save_plot_data:
        results_file = resolve_user_path(args.save_plot_data, project_root)
        df.to_csv(results_file, index=True)
        print(f"Saved time course results to: {results_file}")

    if args.save_plot:
        plot_file = resolve_user_path(args.save_plot, project_root)
        ax.figure.savefig(plot_file, dpi=150, bbox_inches="tight")
        print(f"Saved time course plot to: {plot_file}")

    print("All done!")


if __name__ == "__main__":
    main()
